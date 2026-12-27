"""The bug bounty pages: the hunter's programs, one program and its scope, the bounties that were started, and the reports."""
import datetime

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFormLayout, QLineEdit, QMenu, QPlainTextEdit, QSizePolicy, QSpinBox, QStackedWidget, QWidget)

from valcon_ai.scope import ScopeError
from valcon_ai.text import clean, line

from . import bounty, drafts, platforms
from .hunt_look import Both, EmblemHero, Facts, HuntCard, ReportRow, Reward, front, money
from .look import button, card, label, surface, ui
from .report_page import Editor
from .space import Busy

SHOWN = 200     # rows of one list
CARDS = 24      # programs that are shown at first, and with each click on more
NEW = 90        # days for which a program counts as new
PROGRAMS, MINE, REPORTS, PASTE, CHECK, EDITOR = range(6)


def rows(title, texts, about=""):
    """A card with a title and one line for each text."""
    more = [label(f"and {len(texts) - SHOWN} more", "small")] if len(texts) > SHOWN else []
    return ui.Card(label(title, "heading"), *([label(about, "small")] if about else []), *[label(t, selectable=True) for t in texts[:SHOWN]], *more)


def rule_cards(p):
    """What a tester must know about a program beside its targets. p is what bounty.load returns."""
    found = []
    if p["alerts"]:
        found.append(card(*[label(t, "strong") for t in p["alerts"]]))
    if first := bounty.important("\n".join([p["rules"], *(n for _, n in p["notes"])])):
        found.append(rows("Read these rules first", first, "Lines that Valcon found in the program's text. It can miss some, so read the whole text too."))
    if p["unchecked"]:
        found.append(rows("Also out of scope", p["unchecked"], "The program says this in words, so Valcon can't check it. You have to."))
    return found


def ago(text):
    """How long ago a day was, or None if it is not known."""
    try:
        return (datetime.date.today() - datetime.date.fromisoformat(text)).days
    except ValueError:
        return None


def when(text):
    days = ago(text)
    return "" if days is None else "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"


def read_on(p):
    """When the scope was read, and whether that is long ago."""
    days = ago(p["read"])
    if days is None:
        return "It is not known when this scope was read. Compare it with the program's page."
    return f"Scope read {when(p['read'])}. " + ("Programs change their scope, so read it again before you test." if days > 6 else
                                                "Compare it with the program's page before you test.")


def many(count, one, more=""):
    return f"{count} {one if count == 1 else more or one + 's'}"


def web(link):
    if link.startswith("https://"):
        QDesktopServices.openUrl(QUrl(link))


class Asker(QThread):
    """Asks a platform, so that the window stays responsive."""
    answered = Signal(object, object)

    def __init__(self, ask):
        super().__init__()
        self.ask = ask

    def run(self):
        try:
            self.answered.emit(self.ask(), None)
        except (platforms.PlatformError, ScopeError) as e:
            self.answered.emit(None, clean(surface.reason(e)))


class Start(QWidget):
    opened = Signal(object, bool)       # the folder, and whether to open the sealed workspace instead of Recon
    left = Signal()
    resumed = Signal()                  # back to the open workspace, after a report

    def __init__(self, home):
        super().__init__()
        self.home, self.asker, self.platform = home, None, platforms.ALL[0]
        self.found, self.bounties, self.fresh, self.sent = [], [], {}, None
        self.program = self.plan = None
        self.before, self.guest = None, False
        self.back = surface.Button("", self.go_back, "arrow-left", name="Back")
        self.name = surface.Line("Bug bounty", 1.3, 600, "loud")
        self.name.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self.tabs = surface.Segments([(PROGRAMS, "Programs"), (MINE, "My bounties"), (REPORTS, "Reports")])
        self.tabs.setAccessibleName("Bug bounty")
        self.tabs.chosen.connect(self.show_tab)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search programs")
        self.search.setAccessibleName("Search programs")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(250)
        rule = self.search.sizePolicy()
        rule.setRetainSizeWhenHidden(True)      # so that the tabs stay where they are
        self.search.setSizePolicy(rule)
        self.search.textChanged.connect(self.searched)
        self.bar = ui.page(self.back, self.name, 1, self.tabs, 1, self.search, across=True, margins=(20, 14, 20, 2), gap=12)
        self.error, self.state = label("", "strong"), label("", "small")
        self.talk = ui.Card(self.error, self.state, margins=(18, 11, 18, 12), gap=3)
        self.talk.setMaximumWidth(1000)
        self.stack = QStackedWidget()
        self.insides = []
        for _ in range(EDITOR):
            page, inside = self.make_page()
            self.stack.addWidget(page)
            self.insides.append(inside)
        self.editor = Editor()
        self.editor.closed.connect(self.close_editor)
        self.editor.asked.connect(lambda job: self.ask(job, self.on_send, "", quiet=True))
        self.stack.addWidget(self.editor)
        self.make_paste()
        around = ui.box(across=True, margins=(28, 8, 28, 0))
        around.addStretch(1)
        around.addWidget(self.talk, 1000)
        around.addStretch(1)
        self.setLayout(ui.box(self.bar, around, self.stack, gap=0))
        self.say("")

    @staticmethod
    def make_page():
        """A page with cards below each other, and the layout that they go into."""
        middle = ui.box(gap=16)
        column = QWidget()
        column.setLayout(middle)
        column.setMaximumWidth(1000)
        across = ui.box(across=True)
        across.addStretch(1)
        across.addWidget(column, 1000)
        across.addStretch(1)
        return ui.Scroll(ui.page(across, 1, margins=(28, 14, 28, 28))), middle

    # Moving between the pages

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.name.setVisible(self.width() > 860)

    def open_first(self):
        """The page that the button in Recon opens. With a saved key, this asks the platform for the programs."""
        self.guest = False
        self.tabs.setVisible(True)
        self.back.show()
        self.bounties = bounty.mine(self.home)
        self.show_tab(PROGRAMS)
        self.choose_platform(self.platform)

    def turn(self, page):
        self.stack.setCurrentIndex(page)
        self.bar.setVisible(page != EDITOR)
        self.search.setVisible(page in (PROGRAMS, REPORTS))
        self.search.setPlaceholderText("Search reports" if page == REPORTS else "Search programs")
        self.tabs.show_value({PASTE: PROGRAMS, CHECK: PROGRAMS}.get(page, page))
        scroll = self.stack.widget(page)
        if page != EDITOR:
            scroll.verticalScrollBar().setValue(0)

    def show_tab(self, page):
        self.say("")
        self.asker = None
        if self.stack.currentIndex() != page and self.search.text():
            self.search.clear()
        self.turn(page)
        self.bounties = bounty.mine(self.home)
        (self.fill_programs, self.fill_mine, self.open_reports)[page]()

    def go_back(self):
        if self.stack.currentIndex() in (PASTE, CHECK):
            self.show_tab(PROGRAMS)
        else:
            self.asker = None
            self.left.emit()

    def searched(self, *_):
        if self.stack.currentIndex() == REPORTS:
            self.fill_reports()
        else:
            self.more = CARDS
            self.fill_grid()

    def say(self, text, state=""):
        self.error.setText(text)
        self.error.setVisible(bool(text))
        self.state.setText(state)
        self.state.setVisible(bool(state))
        self.talk.setVisible(bool(text or state))

    def ask(self, what, then, note, quiet=False):
        """Ask a platform without holding up the window. A later question replaces this one."""
        if not quiet:
            self.say("", note)
        asker = Asker(what)

        def answered(found, problem):
            if self.asker is not asker:     # another platform, program or page was chosen meanwhile
                return
            self.asker = None
            if not quiet:
                self.say(problem or "")
            if problem is None:
                then(found)
        asker.answered.connect(answered)
        asker.finished.connect(lambda: self.running.discard(asker))
        self.asker = asker
        self.running.add(asker)
        asker.start()

    running = set()     # threads must live until they end

    def wait(self):
        """Before the window closes: no thread may outlive it, and no word may get lost."""
        self.editor.flush()
        self.asker = None
        for t in list(self.running):
            t.wait()

    # Programs

    def key_of(self, platform):
        """Whether a platform's key is saved. Says so if there is one that can't be used."""
        try:
            return platform.saved() is not None
        except platforms.PlatformError as e:
            self.say(clean(surface.reason(e)))
            return False

    def choose_platform(self, platform):
        """Show the programs of the chosen platform, or ask for its key."""
        self.say("")
        self.asker, self.platform, self.found, self.kind, self.more = None, platform, [], "all", CARDS
        self.fill_programs()
        if self.key_of(platform):
            self.ask(platform.programs, self.on_programs, f"Asking {platform.title} for your programs...")

    def on_programs(self, found):
        self.found = sorted(found, key=lambda p: (not p.open, p.name.lower()))
        self.fill_programs()

    kind, more = "all", CARDS

    def kinds(self):
        """The filters that make sense for these programs: (value, words, which programs)."""
        def young(p):
            days = ago(p.since)
            return days is not None and days <= NEW
        return [k for k in (("all", "All", lambda p: True), ("pays", "Pays", lambda p: p.pays), ("starred", "Starred", lambda p: p.starred),
                            ("known", "Reported to", lambda p: p.reports), ("new", "New", young)) if k[0] == "all" or any(map(k[2], self.found))]

    def fill_programs(self):
        inside = self.insides[PROGRAMS]
        ui.clear(inside)
        inside.addWidget(self.first_card())
        choose = surface.Segments([(p, p.title.replace("Bugcrowd Europe", "Bugcrowd EU")) for p in platforms.ALL])
        choose.setAccessibleName("Platform")
        choose.show_value(self.platform)
        choose.chosen.connect(self.choose_platform)
        self.grid = ui.box(gap=14)
        if not self.key_of(self.platform):
            inside.addLayout(ui.box(label("Connect a platform", "heading"), 1, choose, across=True))
            inside.addWidget(self.key_card())
            return
        kinds = self.kinds()
        self.kind = self.kind if self.kind in [k[0] for k in kinds] else "all"
        filters = surface.Segments([k[:2] for k in kinds])
        filters.setAccessibleName("Which programs")
        filters.show_value(self.kind)

        def filtered(kind):
            self.kind, self.more = kind, CARDS
            self.fill_grid()
        filters.chosen.connect(filtered)
        filters.setVisible(bool(self.found) and len(kinds) > 1)
        inside.addWidget(Both(ui.page(choose, 1, across=True), ui.page(1, filters, across=True), (1, 1), least=720, gap=10))
        inside.addLayout(self.grid)
        inside.addLayout(ui.box(1, surface.Button("A program without a key", self.open_paste, "file-text"),
                                surface.Button("Forget the key", self.forget, "key"), across=True, gap=10))
        self.fill_grid()

    def first_card(self):
        """The large card: the bounty to go on with, or what this page is for."""
        if self.bounties:
            p = self.bounties[0]
            facts = Facts(p["platform"], f"Scope read {when(p['read'])}" if when(p["read"]) else "", *self.numbers(p))
            return front(EmblemHero(p["name"], 262), line(p["name"], 60), facts, tag="GO ON WITH", actions=[
                surface.Button("Open", lambda: self.opened.emit(p["folder"], False), main=True),
                surface.Button("New report", lambda: self.write(p["folder"], drafts.Draft())),
                *([surface.Button("Read its scope again", lambda: self.look_again(p))] if p["number"] else [])])
        pays = sum(bool(p.pays) for p in self.found)
        if self.found:
            note = f"{many(len(self.found), 'program')} on {self.platform.title}" + (f", and {pays} of them pay" if pays else "") + \
                   ". Choose one, and Valcon reads what may be tested and what may not."
        else:
            note = "Choose a program, test only what it allows, and send a report that gets read. No scan starts by itself."
        return front(surface.Hero("hunt", 262), "Get paid for what you find", surface.words(note, 1.04, tone="soft"),
                     actions=[] if self.found else [surface.Button("Start without a key", self.open_paste, "file-text")])

    def numbers(self, p):
        """What a bounty has so far, in words."""
        written = drafts.every(p["folder"])
        open_ = sum(d.state != "sent" for d in written)
        return [many(p["hosts"], "host") if p["hosts"] is not None else "Not scanned yet", many(p["issues"], "lead") if p["issues"] else "",
                many(open_, "draft") if open_ else "", f"{len(written) - open_} sent" if len(written) > open_ else ""]

    def key_card(self):
        p = self.platform
        form, fields = QFormLayout(), []
        form.setSpacing(9)
        for name, secret in p.fields:
            f = QLineEdit()
            if secret:
                f.setEchoMode(QLineEdit.EchoMode.Password)
            fields.append(f)
            form.addRow(name, f)

        def save():
            try:
                p.save(*(f.text() for f in fields))
            except (platforms.PlatformError, OSError) as e:
                self.say(clean(surface.reason(e)))
                return
            self.choose_platform(p)
        fields[-1].returnPressed.connect(save)
        self.key_fields, self.save_key = fields, button("Show my programs", save, main=True)
        left = ui.Card(label(f"Your {p.title} programs", "heading"),
                       label("Make an API key on its website and enter it here once. The key stays on this computer, in a file that only your account can "
                             f"read, and is sent only to {p.title}.", "muted"),
                       form, 1, ui.box(self.save_key, button("Get a key", lambda: web(p.keys)), 1, across=True), gap=12)
        send = ("send", "Sends your report", "Only when you press Send, after you have seen the whole text.") if p.sends else \
               ("clipboard", "Prepares your report", f"{p.title} doesn't take reports from other programs yet, so Valcon copies the text for you.")
        return ui.Sides(left, ui.points(("search", "Shows what may be tested", "Targets, exclusions, rewards and rules, straight from the program."),
                                        ("bell", "Tells you what changed", "New targets since your last visit are where few have looked yet."), send), (1, 1))

    def fill_grid(self):
        if self.stack.currentIndex() != PROGRAMS or not self.key_of(self.platform):
            return
        ui.clear(self.grid)
        words = self.search.text().lower().split()
        fits = next(k[2] for k in self.kinds() if k[0] == self.kind) if self.kind in [k[0] for k in self.kinds()] else lambda p: True
        found = [p for p in self.found if fits(p) and all(w in f"{p.number} {p.name} {p.about}".lower() for w in words)]
        if not found:
            if self.found:
                self.grid.addWidget(label("No program fits this search.", "muted"))
            return
        flow = surface.Flow(272, 14, 3)
        here = {(p["key"], p["number"]) for p in self.bounties if p["number"]}
        self.cards = {}
        for p in found[:self.more]:
            started = (self.platform.key, p.number) in here
            chips = [("Started", True)] if started else []
            chips += [("Pays bounties", True)] if p.pays else [("No bounties", False)] if p.pays is False else []
            chips += [(many(p.reports, "report"), False)] if p.reports else []
            note = "Takes no reports now" if not p.open else p.about or (f"Since {p.since[:4]}" if p.since else p.number)
            c = self.cards[p.number] = HuntCard(p.name, note, chips + [(t, False) for t in p.tags], lambda n=p.number: self.pick(n))
            flow.add(c)
        self.grid.addWidget(flow)
        if len(found) > self.more:
            def show():
                self.more += CARDS
                self.fill_grid()
            self.grid.addLayout(ui.box(1, surface.Button(f"Show more of {len(found)}", show, "chevron-down"), 1, across=True))

    def forget(self):
        self.platform.forget()
        self.choose_platform(self.platform)

    def pick(self, number):
        p = self.platform
        self.stack.widget(PROGRAMS).verticalScrollBar().setValue(0)
        self.ask(lambda: p.program(number), self.review, "Reading the program's scope, rules and rewards...")

    # Without a key

    def make_paste(self):
        self.source = QLineEdit()
        self.source.setPlaceholderText("https://hackerone.com/example, or the program's name")
        self.source.setAccessibleName("The program's page or name")
        self.pasted, self.pasted_out = QPlainTextEdit(), QPlainTextEdit()
        for box, hint in ((self.pasted, "In scope, one on each line:\nexample.com\n*.example.com"), (self.pasted_out, "Out of scope, one on each line:\nblog.example.com")):
            box.setPlaceholderText(hint)
            box.setAccessibleName(hint.split(",")[0])
            box.setFixedHeight(104)
            box.setTabChangesFocus(True)
        inside = self.insides[PASTE]
        inside.addWidget(ui.page(surface.words("A program without a key", 1.7, 600, "loud"),
                                 label("For any platform, and for programs that a company runs by itself.", "muted"), gap=3))
        inside.addWidget(ui.Card(label("1.  Which program is it?", "heading"), self.source,
                                 label("Its page is your written permission to test.", "small"), gap=10))
        inside.addWidget(ui.Sides(
            ui.Card(label("2.  Paste its targets", "heading"), self.pasted, self.pasted_out,
                    ui.box(1, button("Read the targets", self.read_pasted, main=True), across=True), gap=10),
            ui.Card(label("Or open HackerOne's file", "heading"),
                    label("It holds every target and every exclusion.", "muted"), label("•  Open the program on hackerone.com"), label("•  Go to its scope page"),
                    label("•  Choose to download the CSV file"), 1, ui.box(button("Open the CSV file...", self.open_file), 1, across=True), gap=10), (3, 2)))

    def open_paste(self):
        self.say("")        # a message about a key doesn't belong to this page
        self.turn(PASTE)

    def described(self, entries):
        """A program from a file or pasted text, with the page or name that the hunter typed."""
        text = line(self.source.text(), 300)
        if not text:
            raise ScopeError("Enter the program's page or name first. It is your written permission to test.")
        link = text if text.startswith("https://") else ""
        site = link.split("/")[2].removeprefix("www.") if link else ""
        platform = {"hackerone.com": "HackerOne", "bugcrowd.com": "Bugcrowd"}.get(site, "")
        name = line(link.split("?")[0].rstrip("/").rpartition("/")[2] if link else text, 80)
        return bounty.Program(platform, name, link, entries)

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open a program's scope", "", "Scope files (*.csv *.json);;All files (*)")
        if path:
            self.take(lambda: bounty.read_file(path))

    def read_pasted(self):
        self.take(lambda: bounty.read_text(self.pasted.toPlainText(), self.pasted_out.toPlainText()))

    def take(self, how):
        try:
            self.review(self.described(how()))
        except (ScopeError, OSError) as e:
            self.say(clean(surface.reason(e)))

    # One program

    def look_again(self, p):
        """Read a bounty's scope again, to see what changed."""
        platform = platforms.named(p["key"])
        if platform is None or not self.key_of(platform):
            self.say(f"To read this scope again, connect {p['platform'] or 'its platform'} first.")
            return
        self.ask(lambda: platform.program(p["number"]), self.review, f"Reading the scope of {line(p['name'], 60)}...")

    def review(self, program):
        try:
            plan = bounty.sort_out(program.entries)
        except ScopeError as e:
            self.say(clean(surface.reason(e)))
            return
        self.say("")
        self.program, self.plan, self.before = program, plan, bounty.known(self.home, program)
        inside, known = self.insides[CHECK], self.before
        ui.clear(inside)
        paying = sum(e.pays is True for e in program.entries if e.inside)
        facts = Facts(program.platform, many(sum(e.inside for e in program.entries), "target") + " in scope", f"{paying} pay bounties" if paying else "",
                      many(len(program.unwanted), "category", "categories") + " not rewarded" if program.unwanted else "")
        note = label("This is what Valcon read. Compare it with the program's page before you go on.", "muted")
        inside.addWidget(front(EmblemHero(program.name), line(program.name, 80), facts, note, tag="YOU STARTED THIS" if known else "", actions=[
            surface.Button("Open the program's page", lambda: web(program.link), "link")] if program.link else []))
        left, right = ui.box(gap=16), ui.box(gap=16)
        self.fill_left(left.addWidget, program, plan, known)
        self.fill_right(right.addWidget, program, plan, known)
        left.addStretch(1)
        right.addStretch(1)
        sides = ui.Sides(ui.page(*[left]), ui.page(*[right]), (8, 5))
        inside.addWidget(sides)
        self.count()
        self.turn(CHECK)

    def fill_left(self, add, program, plan, known):
        if known and known["entries"]:
            changed = bounty.changes(known["entries"], program.entries)
            if changed:
                add(ui.Card(label(f"What changed since {known['read']}", "heading"),
                            *[label(f"{what}:  {text}", selectable=True) for what, text in changed[:SHOWN]], warm=.10))
            else:
                add(ui.Card(label(f"The scope is the same as on {known['read']}.", "muted"), margins=(18, 13, 18, 14)))
        for part in rule_cards({"alerts": program.alerts, "rules": program.rules, "unchecked": plan.unchecked,
                                "notes": [(t, n) for t, n in plan.targets.items() if n]}):
            add(part)
        ticked = bounty.picked(plan, known)
        self.boxes = {}
        facts = {}
        for e in program.entries:
            if e.inside and (e.pays is not None or e.most):
                facts.setdefault(line(e.text, 300).lower(), " · ".join(filter(None, ({True: "Pays bounties", False: "No bounty"}.get(e.pays, ""), f"up to {e.most}" if e.most in drafts.SEVERITIES else ""))))
        parts = [label(f"May be tested: {len(plan.targets)}", "heading")]
        for t, words in plan.targets.items():
            about = "\n".join(filter(None, (facts.get(t, ""), line(words, 400))))
            parts.append(ui.box(self.box(t, t in ticked), *([self.under(about)] if about else []), gap=1))
        if any(t.startswith("*.") and t[2:] not in plan.targets for t in plan.targets):
            parts.append(label("*.example.com covers the names below example.com, but not example.com itself.", "small"))
        if not plan.targets:
            parts.append(label("Nothing in this scope is plainly a host that may be tested.", "muted"))
        add(ui.Card(*parts, gap=9))
        if plan.offers:
            parts = [label("Decide these yourself", "heading")]
            for o in plan.offers:
                parts.append(ui.box(self.box(o.entry, o.entry in ticked), self.under(o.why), gap=1))
            add(ui.Card(*parts, gap=9))
        if plan.exclude:
            add(rows(f"Never tested: {len(plan.exclude)}", plan.exclude, "A name here also covers every name below it."))
        if plan.unclear:
            add(rows(f"Left out, because it is not clear: {len(plan.unclear)}", [f"{t}: {why}" for t, why in plan.unclear],
                     "To test one of these, read the program's page and add it to scope.toml in the workspace yourself."))
        if plan.others:
            add(rows(f"Not hosts, so Nazron doesn't scan them: {len(plan.others)}", [t + ("" if inside else " (out of scope)") for t, inside, _ in plan.others],
                     "You can test them by hand and write a report about them."))
        if program.rules:
            whole = QPlainTextEdit(clean(program.rules))
            whole.setReadOnly(True)
            whole.setFixedHeight(min(320, 40 + whole.fontMetrics().lineSpacing() * (2 + len(program.rules) // 70 + program.rules.count("\n"))))
            whole.setTabChangesFocus(True)
            whole.setAccessibleName("The program's rules")
            add(ui.Card(label("The program's own text", "heading"), whole))

    @staticmethod
    def under(text):
        """A note below a tick box, in line with its words."""
        return ui.page(label(text, "small", True), margins=(27, 0, 0, 0))

    def fill_right(self, add, program, plan, known):
        self.header, self.rate = QLineEdit(known["header"] if known else ""), QSpinBox()
        self.header.setPlaceholderText("X-Bug-Bounty: your-name")
        self.header.setAccessibleName("Header that the program asks for")
        self.rate.setRange(1, 1000)
        fits = bounty.allowed_rate(program.rules)
        self.rate.setValue(known["rate"] if known and known["rules"] == clean(program.rules)[:300_000] else fits)
        self.rate.setSuffix(" requests a second")
        self.rate.setAccessibleName("Most requests a second")
        self.wrong = label("", "strong")
        self.wrong.hide()
        self.chosen = label("", "muted")
        self.go = button("Use this scope and open" if known else "Start this bounty", lambda: self.create(False), main=True)
        self.seal = button("Start in a sealed workspace", lambda: self.create(True))
        self.seal.setToolTip("Client mode: everything for this program stays in a sealed workspace of its own. "
                             "Only disk encryption protects its files on this computer.")
        add(ui.Card(label("Ready?" if not known else "Go on", "heading"), self.chosen,
                    label("Header, if the program asks for one", "small"), self.header, label("Speed that it allows", "small"), self.rate, self.wrong,
                    self.go, self.seal, label("Nothing is scanned yet. Valcon asks you first.", "small"), gap=9, warm=.06))
        for name, amounts in program.rewards[:6]:
            flow = surface.Flow(128, 9, 2)
            for a in amounts:
                flow.add(Reward(*a, program.currency))
            more = [] if program.currency else [label("The platform doesn't say the currency here. The program's page does.", "small")]
            add(ui.Card(label("Rewards" + (f": {name}" if name else ""), "heading"), flow, *more, gap=11))
        if program.news:
            parts = [label("News from the program", "heading")]
            for title, text, day in program.news[:3]:
                parts += [label(title or "Update", "strong"), label(" · ".join(filter(None, (day, line(text, 260)))), "small", True)]
            add(ui.Card(*parts, gap=6))
        if program.unwanted:
            add(rows("Not rewarded", [t for t, *_ in program.unwanted], "Reports about these earn nothing here, so spend your time elsewhere."))

    def box(self, entry, on):
        b = self.boxes[entry] = QCheckBox(entry)
        b.setChecked(on)
        b.toggled.connect(self.count)
        return b

    def count(self, *_):
        ready = sum(b.isChecked() for b in self.boxes.values())
        self.chosen.setText(f"{many(ready, 'target')} chosen. Everything else is refused." if ready else "Choose at least one target.")
        for b in (self.go, self.seal):
            b.setEnabled(bool(ready))

    def create(self, sealed):
        try:
            folder = bounty.begin(self.home, self.program, self.plan, [t for t, b in self.boxes.items() if b.isChecked()],
                                  self.header.text(), self.rate.value())
        except (ScopeError, OSError, Busy) as e:
            self.wrong.setText(clean(surface.reason(e)))
            self.wrong.show()
            return
        self.fresh.pop(folder, None)
        self.turn(PROGRAMS)
        self.opened.emit(folder, sealed)

    # My bounties

    def fill_mine(self):
        inside = self.insides[MINE]
        ui.clear(inside)
        if not self.bounties:
            inside.addWidget(front(surface.Hero("hunt", 240), "Nothing started yet", surface.words(
                "Choose a program, and it stands here with its hosts, leads and reports.", 1.04, tone="soft"),
                actions=[surface.Button("Choose a program", lambda: self.show_tab(PROGRAMS), main=True)]))
            return
        ask = [p for p in self.bounties if p["number"] and platforms.named(p["key"])]
        self.look = surface.Button("Look for changes", self.look_all, "refresh", main=True)
        self.look.setVisible(bool(ask))
        inside.addWidget(ui.page(ui.box(surface.words("My bounties", 1.7, 600, "loud"),
                                        label("New targets are where few have looked yet. Valcon asks the platforms only when you press the button.", "muted"), gap=3),
                                 self.look, across=True, gap=14))
        flow = surface.Flow(272, 14, 3)
        self.mine_cards = {}
        for p in self.bounties:
            known, alarm, act = self.fresh.get(p["folder"]), "", []
            note = " · ".join(filter(None, (p["platform"], f"Scope read {when(p['read'])}" if when(p["read"]) else "")))
            if isinstance(known, bounty.Program):
                changed = len(bounty.changes(p["entries"], known.entries))
                news = sum(1 for _, _, *day in known.news if day and day[0] > p["read"])
                alarm = ", ".join(filter(None, (many(changed, "change") + " in its scope" if changed else "", many(news, "update") if news else "")))
                note = note if alarm else "Nothing changed, asked just now"
                if alarm:
                    act.append(surface.Button("See it", lambda k=known: self.review(k)))
            elif known:
                note = known
            c = self.mine_cards[p["folder"]] = HuntCard(line(p["name"], 80), note, [(w, "draft" in w) for w in self.numbers(p) if w],
                                                        lambda f=p["folder"]: self.opened.emit(f, False), act, alarm)
            flow.add(c)
        inside.addWidget(flow)

    def look_all(self):
        """Ask the platforms for the scope of each bounty, one after the other."""
        jobs = []
        for p in self.bounties:
            platform = platforms.named(p["key"])
            if p["number"] and platform:
                jobs.append((p["folder"], platform, p["number"], self.key_of(platform)))

        def job():
            found = {}
            for folder, platform, number, key in jobs:
                try:
                    found[folder] = platform.program(number) if key else f"Connect {platform.title} to look for changes"
                except (platforms.PlatformError, ScopeError) as e:
                    found[folder] = clean(surface.reason(e))
            return found

        def then(found):
            self.fresh |= found
            self.fill_mine()
        self.look.setEnabled(False)
        self.ask(job, then, f"Asking for the scope of {many(len(jobs), 'program')}...")

    # Reports

    def open_reports(self):
        self.fill_reports()
        ready = [p for p in platforms.ALL if self.key_of(p)]
        if not ready:
            return

        def job():
            found, problems = [], []
            for p in ready:
                try:
                    found += [(p, r) for r in p.reports()]
                except platforms.PlatformError as e:
                    problems.append(clean(surface.reason(e)))
            return found, problems

        def then(answer):
            self.sent, problems = answer
            self.say("\n".join(problems))
            self.fill_reports()
        self.ask(job, then, "Asking how your reports stand...")

    def fill_reports(self):
        inside = self.insides[REPORTS]
        ui.clear(inside)
        written = [(p, d) for p in self.bounties for d in drafts.every(p["folder"])]
        words = self.search.text().lower().split()
        new = surface.Button("New report", self.choose_bounty, "plus", main=True)
        new.setEnabled(bool(self.bounties))
        inside.addWidget(ui.page(ui.box(surface.words("Reports", 1.7, 600, "loud"),
                                        label("Drafts stay on this computer until you send them." if self.bounties else "Start a bounty first. Then you can write a report for it.", "muted"),
                                        gap=3), new, across=True, gap=14))
        sent = self.sent or []
        waits = sum(r.waits for _, r in sent)
        if sent:
            paid = {}
            for _, r in sent:
                for amount, currency in r.paid:
                    paid[currency] = paid.get(currency, 0) + amount
            flow = surface.Flow(170, 14, 4)
            for icon, title, text, alarm in (("send", "Still open", str(sum(platforms.STATES.get(r.state, ("", True))[1] for _, r in sent)), False),
                                             ("bell", "Waiting for you", str(waits), bool(waits)),
                                             ("shield-check", "Resolved", str(sum(r.state == "resolved" for _, r in sent)), False),
                                             ("sparkles", "Paid by HackerOne programs", ", ".join(money(n, c) for c, n in paid.items()) or "Nothing yet", False)):
                tile = surface.Tile(icon, title)
                tile.say(text, alarm)
                tile.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                tile.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                flow.add(tile)
            inside.addWidget(flow)
        self.report_rows = []

        def listed(title, items, note=""):
            shown = [r for r in items if all(w in f"{r.title} {r.note} {r.state}".lower() for w in words)]
            if shown:
                self.report_rows += shown[:SHOWN]
                inside.addWidget(ui.page(label(title, "heading"), ui.Card(*shown[:SHOWN], margins=(2, 6, 2, 6), gap=0), *([label(note, "small")] if note else []), gap=10))
            return shown
        any_ = listed("Drafts", [self.draft_row(p, d) for p, d in written if d.state != "sent"])
        names = {(p["key"], p["number"]): p["name"] for p in self.bounties}
        there = {(p.key, r.number) for p, r in sent}
        rows_ = [ReportRow(r.title, " · ".join(filter(None, (names.get((p.key, r.program)) or (r.program if p.key == "hackerone" else ""), p.title, r.day))), r.severity,
                           platforms.STATES.get(r.state, (r.state.replace("-", " ").capitalize(), True))[0],
                           "warm" if r.waits else "", " + ".join(money(*m) for m in r.paid), lambda link=r.link: web(link)) for p, r in sorted(sent, key=lambda x: (not x[1].waits, ))]
        rows_ += [self.draft_row(p, d) for p, d in written if d.state == "sent" and (p["key"], d.sent) not in there]
        any_ += listed("Sent", rows_, "Only the 500 newest of each platform are read." if len(sent) >= 500 else "")
        if not any_:
            text = "No report fits this search." if words and (written or sent) else "No reports yet. Open a lead in Nazron and choose \"Write a report\", or start with an empty one."
            inside.addWidget(ui.Card(label(text, "muted")))

    def draft_row(self, p, d):
        state, tone = {"draft": ("Draft", ""), "sending": ("Did it arrive?", "warm")}.get(d.state, ("Sent", ""))
        return ReportRow(d.title or "Without a title", " · ".join(filter(None, (p["name"], d.day or d.changed[:10]))), d.severity, state, tone,
                         action=lambda: self.write(p["folder"], d))

    def choose_bounty(self):
        """A report belongs to a bounty, so ask which one."""
        if len(self.bounties) == 1:
            self.write(self.bounties[0]["folder"], drafts.Draft())
            return
        menu = QMenu(self)
        for p in self.bounties[:40]:
            menu.addAction(line(p["name"], 60).replace("&", "&&"), lambda f=p["folder"]: self.write(f, drafts.Draft()))
        menu.exec(self.cursor().pos())

    def write(self, folder, draft, guest=False):
        """Open a report. A guest comes from an open workspace, and goes back there."""
        try:
            p = bounty.load(folder)
            titles = [d.title for d in drafts.every(folder) if d.number != draft.number]
            titles += [r.title for platform, r in self.sent or [] if p and (platform.key, r.program) == (p["key"], p["number"]) and r.number != draft.sent]
            self.editor.open(folder, draft, titles)
        except (ScopeError, OSError) as e:
            self.say(clean(surface.reason(e)))
            return False
        self.guest = guest
        self.say("")
        self.turn(EDITOR)
        return True

    def on_send(self, answer):
        self.editor.after(answer)

    def close_editor(self):
        if self.guest:
            self.guest = False
            self.resumed.emit()
        else:
            self.show_tab(REPORTS)
