# Hakyon

A local assistant for the Valcon desktop: a window, a terminal command, and a language model that runs on the
same computer with no network access. It answers questions about the system, reads files and logs, suggests
commands and scans, and drafts reports from recorded results.

It is a small model and it makes mistakes. The rules below are enforced by Valcon's code, not by the model.

## What the code enforces

- Every command and scan needs a yes from the user. No setting turns that off.
- Commands the model suggests run in a sandbox: no network, read-only disk, one writable work folder.
- Scans run only against targets in the client's `scope.toml`, inside its dates, with an allowed list of options.
- Text from files, logs and scanners is marked as untrusted before the model sees it.
- A finding is saved only if a run's saved output shows it on a line about that target, and the user confirms it. The evidence kept is the output's own words, not the model's.
- In the folder of a bug bounty program, every web request of a scan sends the program's header, and the scan stays under the
  program's speed. Checks that can't send the header are left out, fingerprintx is refused, and nuclei only takes web
  addresses, because its own search for web servers can't send the header. testssl has no speed limit, and the question before
  it runs says so.
- Where the client has excluded addresses, names are looked up before a scan, and the scan only contacts what was found then.
  testssl and naabu then test one address of the name. A name without an address is refused, because it could get an excluded one.
- Nuclei's checks that contact another company, for example to try a key that they found on the client's page, are left out.
- dnsx, naabu, httpx and katana ask the computer's own DNS servers, not public ones.
- Suggestions, answers, runs and refusals are written to `log.jsonl` in the client's folder.
- A client's folder that holds a link is not opened. In a folder from someone else, it could lead Valcon to other files.
- The model does not run sqlmap, Metasploit, ZAP or BloodHound. It explains them, and the tester runs them.
- CVE descriptions come from the nuclei templates on the computer, which the scanning tools bring (`TOOLS=1`).
  Without a record, Valcon says so itself, because the model may answer from memory anyway and be wrong. A CVE
  number that the model brings up from memory is pointed out.
- When a question names a game that Gaming's list has, Valcon's own answer goes along with it (`games.py`): the anti-cheat, whether it
  runs, and the allowed ways to play. Names that are usual words, such as Rust, count only in a question about playing.
- What a downloaded program is and what runs it, the assistant asks `valcon-open --json`. The file is not opened.
- `handbook/words.json` has the words that people use for each part of the documentation and that its text lacks.
- After each answer, Valcon looks up the names in it: its own commands, its shortcuts, and the Debian packages in an
  `apt install`. What does not exist is pointed out under the answer.

## What it knows about Valcon

A small model invents menus and commands when it isn't told them, and it tells even the right part of the documentation wrongly.
So Valcon looks a question up itself first (`knowledge.py`, a keyword search that takes a few milliseconds):

- **A part has exactly the name that was asked for** ("How do I delete a file for good?", "What is Nazron?"): it is shown word for
  word with its source, at once and without the model.
- **What a guess must not decide** (`ALWAYS`): "can I scan any website" gets the part about permission, and "I clicked a phishing link" the
  one about what to do first. A few clear words settle it, and for others the model says yes or no to what the question is about: words
  alone took "can I scan any file for viruses" for a question about the law. In `tests/results/questions-always.txt`, 100 of 104 were right, after
  the rules had been changed with a part of them. The four others were missed, none got a part that doesn't belong to it.
- **Some parts might answer it:** the model says yes or no to each of the best three, about 3 seconds each. It can check a text much better
  than it can retell one, or choose among several. A sure yes, and that part is shown word for word.
- **None does:** the assistant says that it doesn't know, and lists the nearest parts to read by number.
- **Everything else goes to the model:** requests, questions about this computer or a file, about games (see below), and general ones.
  Parts that fit go along with the question. A line below the answer says whether the model had such parts, or only its memory.

`explain` after any of the first four has the model answer the same question.

No part is shown because its words fit well: that way, "does reinstalling delete my home folder" got "Do my settings stay when I
remove an app?". The model says no too often rather than too seldom, above all where the right answer is "No, that isn't possible".
Then the part is mostly the first on the list. `HAS` and `STORY` in `knowledge.py` say when parts are worth a look, `YES` and `CERTAIN` in
`chat.py` what counts as a yes. Check a change of them with questions that no answer was written for: the ones that the answers were
written for look much better than they are.

What it looks things up in:

- `includes/usr/share/valcon-ai/answers/`: short answers to what people ask most, each a heading, a line of keywords and the answer as the
  user sees it. **When a part of Valcon changes, correct its answers here too.** Names of buttons must be the ones on the screen.
- `includes/usr/share/valcon-ai/knowledge/`: short notes, written by hand, each under 1,500 bytes. **A new or changed part of Valcon
  needs its line here**, and a question in `test_knowledge`. Any package can add a note.
- `includes/usr/share/valcon-ai/handbook/`: the documentation of Valcon's website as plain text. Don't edit it. When the website's pages
  change, run `python3 handbook.py FOLDER` with the folder that holds them. The pages are not in this repository: take the newest ones
  from the website's own source, because the public website can be behind it and building from an older state drops lines. Where a
  page is behind the system, `CORRECTIONS` in `handbook.py` puts the right words in. Read `git diff` afterwards: only what the
  website changed should differ.

A change of look is one of a fixed list of settings with a checked value. Valcon builds the command, shows it, and
waits for a yes. These commands run outside the sandbox, because they talk to the running desktop.

The model server runs in its own sandbox and is reached through a socket in the user's private folder.

## Settings, effort and models

In the window, effort is beside the question box. The gear opens one page with effort, the models (use, download,
cancel, remove, add your own file), memory, processor cores and the scan limits. A change that the model cannot
start with is given up, and the one that worked comes back. In a terminal:

    valcon-ai settings                  # every setting and what it does
    valcon-ai effort high               # low, medium or high
    valcon-ai model                     # the models: which are here, which is in use
    valcon-ai model get large           # download one; a stopped download goes on where it was
    valcon-ai model use large           # switch
    valcon-ai model add ~/my.gguf       # keep a model file of your own in the list
    valcon-ai model remove large

In a chat the same are `/settings`, `/set`, `/effort` and `/model`, and `/open` and `/new` move to a client's folder.

Effort decides whether the model thinks before it answers, how long an answer may be and how many steps it takes:
low (short answers, 3 steps), medium (the default) and high (thinks first, 8 steps, several times slower).

A model from the list is downloaded only when the user asks, is pinned by its SHA-256, and goes to
`~/.local/share/valcon-ai/models/`. Besides scans, which each need a yes, the download is
the only part of the assistant that uses the network; the model server still runs without it. A user's own file runs in the same sandbox.

## The graphics card

`valcon-ai set graphics_card on`, or the switch in Settings, lets the model use a graphics card through Vulkan. It is off by
default, because it has not been tried on a real card yet. It needs Debian's `libggml1-backend-vulkan`, which is not in the image:
4.4 MB to download and 43 MB on the disk. What that package needs is in the image already.

As much of the model as fits goes in the card's memory, and 1 GB of it stays free for the desktop. If the model does not start that
way, it starts again on the processor and says why in one line. Settings shows which card it runs on, and how much of it.

With it on, the model's sandbox also sees (`card.py`):

- the render node of each card (`/dev/dri/renderD*`), and the card's own folder in `/sys`, read-only;
- for NVIDIA's driver, its devices `nvidiactl`, `nvidia0`, `nvidia-modeset` and `nvidia-uvm`, and the links in `/etc/alternatives`
  and `/etc/vulkan` that lead to its files.

There is still no network, no display and nothing of the user's. The kernel's graphics driver is a large piece of code, so
the model's server can reach more of the system with this on than without it.

## Changing the look

Ask in plain words, such as "make it white", "make the accent pink" or "use /home/me/falcon.png as my wallpaper".
It can change the theme, accent colour, wallpaper, text size, bar, window snapping, gaps and workspaces, and the terminal's
settings on images that have `valcon-terminal`. For other things it can open the right settings page.

To undo, press Undo under the answer, or type `undo`. The last 20 changes are kept. The same changes work without
the model:

    valcon-ai look              # what can be set
    valcon-ai look theme light
    valcon-ai undo

## Build

    sudo AI=1 ./desktop/build.sh

Add `TOOLS=1` for the scanners and their CVE records, and `RECON=1` for [Nazron](../recon/README.md). The image for
users has all three, see [the decisions](../../docs/decisions.md).

The first build compiles the model server (about 8 minutes on 4 cores) and downloads the 2.5 GB model. Both are kept in
`output-desktop/ai/`: the server until `runtime/` changes, the model as long as it has the checksum in `models.toml`,
which each build checks. An image built without `AI=1` is unchanged.

## Test

    python3 tests/test_assistant.py     # the rules, with a scripted model
    python3 tests/test_window.py        # the window; needs PySide6
    python3 tests/model_test.py         # the real model, on a system with the assistant installed
    python3 tests/scans_test.py         # every scan with the real tools; only in a container, see the file
    python3 tests/question_test.py tests/questions.json   # 81 everyday questions to the real model, about an hour on 4 cores
                                        # --model FILE.gguf asks another model
    python3 ../tests/ai_test.py         # the assistant inside the image, in QEMU (--look-only skips the model)

Results of the last real-model run are in `tests/results/`.

`scans_test.py` needs an image with the scan tools, like Recon's `company_test.py`. It runs each tool with its options and
every kind of target against small servers in a container without a network. Run it after a change to `tools.py` or an update of a tool.

## Contents

| Path | Contents |
| --- | --- |
| `includes/usr/lib/valcon-ai/` | The assistant, in Python |
| `includes/usr/share/valcon-ai/` | Model list, chat template, and the notes, short answers and documentation that the assistant looks things up in |
| `includes/etc/valcon-ai/config.toml` | Settings: name, model, effort, context, threads, scan speed |
| `runtime/build.sh` | Builds llama.cpp's server as a Debian package |

To rename the assistant, change `name` in `config.toml` and `Name` in `valcon-ai.desktop`. To add a model to the
list, add it to `models.toml` with its size and SHA-256. Licences are in `includes/usr/share/doc/valcon-ai/THIRD-PARTY.md`.

## Measured

On a 4-core 2.1 GHz cloud machine without a GPU: the model loads in about 5 seconds from a fast disk, uses about
4.7 GB of memory and writes about 5 tokens a second, so an answer takes 20 seconds to 2 minutes. Use it on a
computer with at least 8 GB. With less than 4.7 GB free it says so and does not load the model.

Real-model results are in `tests/results/`:

- `questions-second-round.json`, 25 December 2026: 48 new questions, asked once of the assistant before it showed the documentation
  word for word, of the same with two other models, and of the assistant after that change. Nobody who worked on it had read the
  questions. Two judges, both AI models, read all 192 answers without being told which was which, and agreed on 184:

  | Answers of 48 (first judge / second judge) | Right | Partly right | Doesn't know | Wrong | of these harmful |
  |---|---|---|---|---|---|
  | Before, Qwen3 4B (the present model) | 11 / 10 | 11 / 11 | 2 / 2 | 24 / 25 | 5 / 5 |
  | Before, with Qwen3.5 4B | 12 / 11 | 18 / 20 | 0 / 0 | 18 / 17 | 6 / 5 |
  | Before, with Granite 4.2 3B | 8 / 8 | 10 / 11 | 4 / 4 | 26 / 25 | 9 / 8 |
  | **After, Qwen3 4B** | **24 / 23** | **5 / 6** | **17 / 17** | **2 / 2** | **0 / 0** |

  Eight of the questions have no answer in Valcon; saying so counts as right there. The whole answer took 33 seconds before and 7
  after (medians). What limits this count: the judges could tell the new version by its form, and one answer had been written for a
  question that resembles one of the 48. The weak spot was "I don't know": 17 of the 40 questions that have an answer ended there,
  among them 7 of the 9 about safety and dangerous steps. Nine answers were written after that, for questions of this count, so
  these 48 can't be used again and the numbers above don't include them.
- `questions-shown-parts.json`, later the same day: 157 other short questions, written by a check of the version above. That version showed
  58 parts without asking the model, 39 of them right, 16 about something else and 3 that could do harm, such as how to delete a vault
  for "forgot vault password". Since then the model checks every part. With the same questions it showed 68: 5 are about something else
  and none could do harm. The second reading was done by the AI that made the change, with a look at which part was shown, so it isn't
  a blind count. 59 questions ended in "I don't know" and 30 went to the model. A shown part took 2.4 seconds, not at once as before.
- `questions-before-after.json`, the first round, 25 December 2026: 36 everyday questions about Valcon, games and security work, asked once of the
  assistant as it was in the image of 24 December and once with the documentation. Nobody who worked on the change had read
  the questions; the patterns of three had been seen in a log. One judge, itself an AI model, read the answers without knowing which
  was which: right 3 before and 15 after, partly right 5 and 9, wrong 28 and 12. The first word came after 25 seconds before and 17
  after, the whole answer after 53 and 37 (medians). The worst answers, such as calling a program from a mail safe, were
  repaired afterwards. After that only a few of the questions were asked again, so there is no newer count.
- `model-results.json`: 17 questions with the scanners installed, including a scan, a finding and a report. 15
  passed on the full run and 2 when asked again after a fix. In one passing answer it named a package that
  Debian does not have.
- `model-results-image.json`: 13 questions run from the built image's own files with no network, without the
  scanners. All 13 passed the automatic check, but reading them shows two weak answers. Asked about CVE-2021-44228
  it described a Windows SMB flaw, which is wrong; the check passed only because Valcon added its own warning that
  it had no record. Asked how to confirm a SQL injection it first looked at the network for no reason.

It is a small model. Check what it says before you rely on it.

Changes of look, asked of the real model offline: "make it white", a pink accent, the user's own picture, bigger text
and the bar on the left were done right, and "make it red" offered a red accent. "I want a dark look with red" set
the dark theme and only suggested the accent. In QEMU each change and its undo worked on the real desktop
(`../tests/results-ai/`). Without KVM the model in the virtual machine is too slow to finish an answer in an hour.

The smaller model for slow computers, Qwen3.5 2B (`valcon-ai model get light`, 1.3 GB), passed 8 of 13 questions
with an earlier version of the assistant's code and used at most 2.1 GB of memory. Its speed has not been compared
with the standard model under equal conditions. It is less accurate, so it is only an option.
