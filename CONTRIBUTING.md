# Contributing

Issues and pull requests are welcome, from people and from their agents.

- **Reports from a radio are the most useful thing.** Say the firmware versions (`radio/check.py` prints them), what you did and what you saw.
- **Say how you know.** Measured on a radio, simulated, read in the code, or a guess: the documents mark which, and so should a change to them.
- **Never commit Yaesu's firmware,** original or modified: no `.SFL`, images, netlists or disassembly. A check on every push looks for them.
- **Nothing here may write to a radio without its owner asking for it.** Tools that write say so in their first line and give back what they changed.
- Run the tests of what you touch: [Build and simulate](docs/build.md#commands).

The code is MIT. By contributing you agree to that.
