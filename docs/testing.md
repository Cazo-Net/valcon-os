# How the system is tested

## The small Buildroot system

`make test` boots `output/images` in QEMU, logs in over the serial console and runs the
checks in `tests/boot_test.py`. It exits with an error if any check fails. The VM uses a
throwaway disk snapshot and QEMU's private user network.

| File in `tests/results/` | Contents |
| --- | --- |
| `boot.log` | The unedited serial console of the last test run |
| `results.json` | Each check with its measured value |
| `reproducible.txt` | Image hashes from two clean builds |
| `build-environment.txt` | The host and tool versions used, and the build time |

`make reproducible` compiles everything twice and compares the kernel and root filesystem
images. Expect it to take twice the time of one build.

## The desktop's own tests

    tests/checks/run.py             # each test in its own Debian 13 container, and the syntax of all files
    tests/checks/run.py --native    # compile Files, Editor and the traffic counter, and run their tests

They need only Docker, and no virtual machine. The containers have no network. GitHub runs both for
every pull request, for `main`, and once a week, because Debian's packages change too
(`.github/workflows/tests.yml`). A new `test_*.py` or `test_*.sh` is found by itself. A few tests need
more than a container: the command names them at the end and says what they need.

They don't replace the tests of the whole system. The image is still built by hand and started in QEMU
with the tests in `desktop/tests/`, before each release. `desktop/tests/image_test.py` runs the two
most important ones and makes one report with screenshots (see [desktop/README.md](../desktop/README.md#test)).
