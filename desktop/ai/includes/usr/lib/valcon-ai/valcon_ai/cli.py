"""The valcon-ai command."""
import argparse
import os
import shlex
import sys
import termios
import threading
from pathlib import Path

from . import card, config, library, look
from .chat import PERSONAL, Chat
from .engagement import HOME, Engagement, create
from .model import Model, ModelError
from .scope import ScopeError
from .text import clean, line


def say(text="", end="\n"):
    print(clean(text), end=end, flush=True)


def confirm(question):
    """Ask on the terminal. Only a typed yes counts, and not one typed before the question."""
    try:
        with open("/dev/tty", "r+b", buffering=0) as tty:
            termios.tcflush(tty, termios.TCIFLUSH)
            tty.write(f"{question} [y/N] ".encode())
            return tty.readline().decode(errors="replace").strip().lower() in ("y", "yes")
    except OSError:
        say("There is no terminal to ask on, so the answer is no.")
        return False
    except KeyboardInterrupt:
        say()
        return False


class Terminal:
    """The terminal front end for Chat."""

    def __init__(self):
        self.midline = False

    def stream(self, text):
        say(text, end="")
        self.midline = not text.endswith("\n")

    def say(self, text):
        if self.midline:
            say()
        self.midline = False
        say(text)

    def ran(self, what):
        self.say(f"[{line(what)}]")

    def can_undo(self, title):
        self.say('Type "undo" to go back.')

    def confirm(self, p):
        self.say(f"\n  {p.title}")
        for part in p.command.splitlines():
            say(f"    {part}")
        for label, text in p.rows:
            say(f"  {label}: {text}")
        return confirm(f"  {p.question}")


def warm(chat):
    try:
        chat.warm()
    except (ModelError, KeyboardInterrupt):
        pass  # the first question reports it


HELP = """/open NAME  work in a client's folder        /new NAME  make one
/scope      show the approved targets, and load changes to scope.toml
/runs       list the commands that ran      /findings  list the recorded findings
/report     write a draft report            /clear     forget this conversation
/effort     low, medium or high             /model     list the models, or switch: /model NAME
/settings   show the settings               /set KEY VALUE  change one
/quit       leave                           "undo" takes back a change of look"""


def command(chat, text):
    """Handle a /command. Returns False to leave, "restart" to load the model again,
    another Chat to carry on in, or True."""
    e = chat.engagement
    name, _, rest = text.partition(" ")
    rest = rest.strip()
    if name in ("/quit", "/exit"):
        return False
    if name == "/help":
        say(HELP)
    elif name == "/clear":
        chat.start()
        say("Conversation cleared.")
    elif name in ("/open", "/new"):
        if not rest:
            say(f"Give the folder's name: {name} NAME")
            return True
        other = new(rest) if name == "/new" else find_engagement(rest)
        show_scope(other)
        say("  A new conversation starts in this folder.")
        return Chat(chat.model, chat.settings, chat.ui, other)
    elif name == "/runs":
        for r in chat.space.runs():
            say(f"  {r['run']}. {shlex.join(r['command'])} ({r['result']})")
    elif name in ("/effort", "/set", "/model", "/settings"):
        key, _, value = rest.partition(" ") if name == "/set" else (name[1:], "", rest)
        if name == "/settings" or (name == "/set" and not value):
            show_settings(chat.settings)
        elif name == "/model" and not rest:
            list_models(chat.settings)
        elif name == "/effort" and not rest:
            show_effort(chat.settings)
        else:
            return change(chat.settings, key, value)
    elif name not in ("/scope", "/findings", "/report"):
        say("Unknown command. Type /help.")
    elif not e:
        say("Open a client folder first: /open NAME, or /new NAME")
    elif name == "/scope":
        e.reload_scope()
        show_scope(e)
        chat.start()
        say("  The conversation starts again with this scope.")
    elif name == "/findings":
        for f in e.findings():
            say(f"  {f['severity']}: {f['title']} on {f['target']} ({f"run {f['run']}" if f['run'] else 'found by hand'})")
    else:
        say(f"Draft written to {chat.report()}. Check every statement before you send it.")
    return True


def change(settings, key, text):
    """Change one setting and keep it. Returns "restart" if the model has to be loaded again, or True."""
    value = config.value(key, text)
    if key == "model":
        library.use(value, settings)
    else:
        config.save(key, value)
        settings[key] = value
    say(f"{config.ABOUT[key][0]}: {config.model_title(value) if key == 'model' else config.shown(value)}")
    if key == "graphics_card" and value and (why := card.missing()):
        say(why)
    return "restart" if key in config.RESTART else True


def show_effort(settings):
    for level, about in config.EFFORTS.items():
        say(f"{'*' if level == settings['effort'] else ' '} {level:7} {about}")


def show_settings(settings):
    for key, (title, about) in config.ABOUT.items():
        say(f"  {key} = {config.shown(settings[key])}\n      {title}: {about}")
    say(f"Change one with: valcon-ai set KEY VALUE, or /set KEY VALUE in a chat.\nThey are kept in {config.USER}")


def list_models(settings):
    for e in library.entries(settings["model"]):
        if e.path:
            state = "in use" if e.name == settings["model"] else "on this computer"
        else:
            state = f"{e.size / 1e9:.1f} GB to download"
            if e.partial:
                state += f", {e.partial / 1e9:.1f} GB is here already"
        mark = "*" if e.name == settings["model"] else " "
        needs = f", for {e.memory} GB of memory or more" if e.memory else ""
        say(f"{mark} {e.name}: {e.title}{needs} ({state})")
        if e.about:
            say(f"      {e.about}")


def show_scope(e):
    s = e.scope
    say(f"  Client: {s.client}\n  Permission: {s.authorisation}\n  Targets: {', '.join(s.targets)}")
    if s.exclude:
        say(f"  Excluded: {', '.join(s.exclude)}")
    if s.start or s.end:
        say(f"  Dates: {s.start or 'any'} to {s.end or 'any'}")
    try:
        s.check_open()
    except ScopeError as err:
        say(f"  Nothing can run now: {err}")


def new(name):
    say("Enter only what the client has approved in writing.")
    return create(name, *(input(q) for q in (
        "Client name: ", "Reference or date of the written permission: ", "Approved targets, separated by spaces: ",
        "Excluded targets, if any: ", "First day of testing, as 2027-01-31, if any: ", "Last day of testing, if any: ")))


def model_command(args, settings):
    if args.action == "list":
        list_models(settings)
        say("Switch with: valcon-ai model use NAME. Get one with: valcon-ai model get NAME")
        return
    if not args.name:
        raise config.ConfigError(f"Say which: valcon-ai model {args.action} NAME")
    if args.action == "get":
        m = library.listed(args.name)
        if m["memory"] > library.total_memory():
            say(f"Note: this model is meant for computers with {m['memory']} GB of memory or more.")
        say(f"Downloading {m['title']}, {m['size'] / 1e9:.1f} GB, from {m['url'].split('/')[2]}.")
        shown = [-1]

        def progress(done, size):
            if done * 100 // size != shown[0]:
                shown[0] = done * 100 // size
                print(f"\r{shown[0]}%", end="", flush=True)
        library.download(args.name, progress)
        say(f"\nDone. To use it: valcon-ai model use {args.name}")
    elif args.action == "use":
        library.use(args.name, settings)
        say(f"Hakyon now uses {config.model_title(settings['model'])}.")
    elif args.action == "add":
        library.add(args.name, settings)
        say(f"Hakyon now uses {config.model_title(settings['model'])}.")
    else:
        library.remove(args.name, settings)
        say("Removed.")


def look_command(args):
    """Change the look straight from the terminal. No model is needed for this."""
    if not look.available():
        raise ValueError("This system has no Valcon desktop to change.")
    changer = look.Look(PERSONAL)
    if args.action_name == "look" and not args.setting:
        say(f"Settings: {', '.join(look.settings())}\n{look.describe()}")
        return
    setting = "undo" if args.action_name == "undo" else args.setting
    change = changer.plan(setting, " ".join(getattr(args, "value", [])))
    changer.apply(change)
    say(f"Done: {change.words}")
    if setting not in ("undo", "settings"):
        say("Undo it with: valcon-ai undo")


def find_engagement(name):
    if name:
        for folder in (Path(name), HOME / name):
            if (folder / "scope.toml").is_file():
                return Engagement(folder)
        raise ScopeError(f"There is no client folder {name!r}. Make one with: valcon-ai new {name}")
    return Engagement(".") if Path("scope.toml").is_file() else None


def parse(argv):
    p = argparse.ArgumentParser(prog="valcon-ai", description="A local assistant for this system and for authorised security tests.")
    sub = p.add_subparsers(dest="action_name", metavar="COMMAND")
    c = sub.add_parser("chat", help="open a chat, in a client's folder if you name one (the default)")
    c.add_argument("client", nargs="?")
    c = sub.add_parser("window", help="open the assistant's window")
    c.add_argument("client", nargs="?")
    c = sub.add_parser("new", help="start a folder for a client, with the approved scope")
    c.add_argument("name")
    c = sub.add_parser("ask", help="answer one question and stop")
    c.add_argument("question", nargs="+")
    c = sub.add_parser("look", help="change the desktop's look, for example: valcon-ai look theme light")
    c.add_argument("setting", nargs="?")
    c.add_argument("value", nargs="*")
    sub.add_parser("undo", help="undo the last change of look")
    c = sub.add_parser("model", help="list the models, download, choose, add or remove one")
    c.add_argument("action", nargs="?", choices=["list", "get", "use", "add", "remove"], default="list")
    c.add_argument("name", nargs="?", help="a name from the list, or for add the path of a .gguf file")
    c = sub.add_parser("effort", help="how hard the assistant works: low, medium or high")
    c.add_argument("level", nargs="?", choices=list(config.EFFORTS))
    sub.add_parser("settings", help="show the settings")
    c = sub.add_parser("set", help="change a setting, for example: valcon-ai set free_memory 30")
    c.add_argument("key")
    c.add_argument("value", nargs="+")
    argv = argv or ["chat"]
    if argv[0] not in ("-h", "--help", *sub.choices):
        argv = ["chat", *argv]
    return p.parse_args(argv)


def talk(chat):
    """The chat at the terminal. Returns None to leave, or the Chat to go on with after the model has loaded again."""
    while True:
        try:
            text = input("\n> ").strip()
        except KeyboardInterrupt:
            say()
            continue
        if text.startswith("/"):
            try:
                done = command(chat, text)
            except (ScopeError, config.ConfigError, OSError, ValueError) as e:
                say(line(e))
                continue
            except KeyboardInterrupt:
                say()
                continue
            if done is False:
                return None
            if done == "restart":
                return chat
            if isinstance(done, Chat):
                chat = done
        elif text:
            if chat.settings["effort"] == "high":
                say("(thinking first; this takes a while)")
            chat.ask(text)
            say()


def converse(settings, engagement, question=None):
    """Load the model and answer one question, or chat. A switch of model loads again, and goes back if it fails."""
    if question:
        chat = Chat(None, settings, Terminal(), engagement)
        chat.once = True
        if chat.documented(question):
            say()
            return 0  # no need to load the model
    worked = None  # the settings that the model last loaded with
    while True:
        try:
            path = config.model_path(settings["model"])
            say(f"{settings['name']} is starting. It runs on this computer only.")
            model = Model(path, settings, config.template_path(settings["model"]))
            try:
                model.wait()
            except BaseException:
                model.close()
                raise
            if model.note or model.place:
                say(line(model.note or f"The model runs on {model.place}."))
        except (config.ConfigError, ModelError) as e:
            if worked is None:
                raise
            say(line(e))
            say("Going back to what worked before.")
            for key in config.RESTART:
                if settings[key] != worked[key]:
                    config.save(key, worked[key])
                    settings[key] = worked[key]
            continue
        with model:
            worked = dict(settings)
            chat = Chat(model, settings, Terminal(), engagement)
            if question:
                chat.once = True
                chat.ask(question)
                say()
                return 0
            if engagement:
                show_scope(engagement)
            threading.Thread(target=warm, args=(chat,), daemon=True).start()
            say("Ask a question, or type /help.")
            chat = talk(chat)
            if chat is None:
                return 0
            engagement = chat.engagement


def main(argv=None):
    args = parse(sys.argv[1:] if argv is None else argv)
    try:
        settings = config.load()
        if args.action_name == "model":
            model_command(args, settings)
            return 0
        if args.action_name in ("effort", "set"):
            key, text = ("effort", args.level) if args.action_name == "effort" else (args.key, " ".join(args.value))
            if text:
                change(settings, key, text)
            else:
                show_effort(settings)
            return 0
        if args.action_name == "settings":
            show_settings(settings)
            return 0
        if args.action_name in ("look", "undo"):
            look_command(args)
            return 0
        engagement = None
        if args.action_name == "new":
            engagement = new(args.name)
            say(f"Made {engagement.folder}")
        elif args.action_name in ("chat", "window"):
            engagement = find_engagement(args.client)
        if args.action_name == "window":
            from .window import main as window  # needs a display, which the other commands do not
            return window(settings, engagement)
        return converse(settings, engagement, " ".join(args.question) if args.action_name == "ask" else None)
    except EOFError:
        say()
        return 0
    except KeyboardInterrupt:
        say()
        return 130
    except library.Cancelled:
        return 130
    except BrokenPipeError:  # the other end of a pipe, such as head, has read enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except (config.ConfigError, ScopeError, ModelError, OSError, ValueError) as e:
        print(f"valcon-ai: {clean(str(e))}", file=sys.stderr)
        return 1
