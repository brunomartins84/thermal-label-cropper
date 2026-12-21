# thermal-label-cropper

Automatically detects and crops shipping labels from PDFs for thermal printer printing.

## How it works

Pass a PDF and the script detects content blocks using pixel analysis (NumPy + PyMuPDF):

- **2+ blocks found** → saves each as a separate PDF (`-bloco1.pdf`, `-bloco2.pdf`, …)
- **1 block found** → saves it as `-auto.pdf`, as long as it covers no more than 85% of the page
- **Detection fails** — no block at all, or that single block covering almost the whole page → opens a browser UI so you can see the detected blocks and drag a crop rectangle manually

Detection scans both **vertically and horizontally**, so labels placed side-by-side are handled correctly — provided the whitespace between them clears `--gap`.

That is why the `--gap` default is 2 mm and not something rounder. Melhor Envio
ships a single A4 with the Correios label and the DACE side by side, 2.47 mm
apart. At the old 5 mm default the two read as one 205 mm-wide block, and
because it covered only 46% of the page it passed the 85% check and was saved
as an `-auto.pdf` with no warning — twice as wide as the 100 mm roll. 2 mm sits
above the 1.5 mm `--bridge` removal and below the real gap. 2.5 mm does not
work: at the 3× render zoom that gap is 21 px against a 21.26 px threshold.

`detector.py` carries the same default, not just the CLI. `server.py` calls
`detect_regions(page)` with no arguments, so changing only `crop_web.py` would
fix the Mac and leave the phone flow splitting on the old figure.

Nuvemshop breaks that approach: its labels have white gaps *inside* them wider
than the one separating Melhor Envio's, so no single `--gap` suits both and one
page came out as nine slices. It does place each label as one whole image,
though. When everything printed on the page sits inside label-sized,
non-overlapping images, each image becomes a block and the pixel scan (with
`--gap` and `--bridge`) is skipped. Any other page goes through the scan as before.

The 85% check still only looks at area, so a block that is far too wide for the
roll can slip through whenever it is short enough. Comparing the block's width
against the roll would close that.

## Requirements

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Versions are pinned in `requirements.txt`, and `magic` expects to find that `.venv`
in the repo folder.

Homebrew deletes the old formula when it upgrades Python, which leaves
`.venv/bin/python` pointing at an interpreter that no longer exists. `activate`
says nothing about it — it only puts the directory on `PATH` — so every command
died on `command not found: python`, with nothing pointing at the venv as the
cause. That is what happened in Nov 2026, a few weeks after python@3.14 gave
way to 3.15. `magic` now checks the interpreter before activating and prints
the command that recreates the venv; recreating it is the whole fix, since the
pins install clean on the new version.

## Usage

```bash
.venv/bin/python crop_web.py label.pdf
```

Or drop PDFs into `~/Downloads/pdf-label/` and use the `magic` helper (see below).

### Options

| Flag | Default | Description |
|---|---|---|
| `--pages 1,3` | all | Process only specific pages |
| `--margin MM` | 2 mm | Extra margin around each crop |
| `--gap MM` | 2 mm | Minimum whitespace gap to separate two blocks |
| `--bridge MM` | 1.5 mm | Thin lines (borders, cut marks) smaller than this are ignored |
| `--threshold N` | 245 | Pixel brightness below this counts as content |
| `--sort-by-size` | off | Sort blocks largest-first instead of by position |
| `--dry-run` | off | Show detected blocks without saving any files |
| `--clean` | off | Delete generated crops, keep originals |
| `--clean-all` | off | Delete all PDFs in the folder |
| `--pending` | off | Process only originals that have no crops yet |

`--pending` matches crops against the whole original name, not just its prefix,
so `Etiqueta-2-bloco1.pdf` is not mistaken for a crop of `Etiqueta.pdf` and the
latter still gets processed.

A file counts as a generated crop when it ends in `-bloco<N>.pdf`, `-auto.pdf`,
`-manual.pdf`, or an 8-character hex suffix from the manual UI. Everything else is
treated as an original and left alone by `--clean`.

## magic helper

`magic` wraps the whole workflow — cropping, printing and printer recovery — so it
runs from any directory. Install it by symlinking the version tracked here:

```bash
ln -sf ~/Downloads/pdf-label/magic ~/bin/magic
```

| Command | Action |
|---|---|
| `magic` | Crop the originals that have no crops yet, and refresh the printer's label geometry |
| `magic file.pdf` | Crop that file specifically, even if already done |
| `magic --dry-run` | Preview detected blocks without saving |
| `magic --print-preview` | List which crops would be printed — touches nothing |
| `magic --print` | Print the crops, one job at a time |
| `magic --fix` | Recover the printer when it goes offline |
| `magic --clean` | Delete generated crops, keep originals |
| `magic --clean-all` | Delete everything |

`--print` and `--print-preview` only ever pick up generated crops (`-bloco*`,
`-auto`, `-manual`, uuid suffix) — the original PDF you saved from the website is
never sent to the printer.

`--print` queues every crop at once and then watches the queue until it drains.
The printer re-enumerates on USB after each job, alternating between two
descriptors, so the queue's device URI goes stale between jobs; the watcher
repoints it as soon as that happens, which keeps the jobs flowing without
having to serialise them.

Every crop goes through `fit_label.py` before being sent: it lands centred on a
100x150mm page, rotated when that allows a larger scale, and shrunk to leave a
3% safety margin. CUPS' own `-o fit-to-page` has no effect here — the chain ends
at the vendor's `rastertodlabel` filter and the fitting is lost — so a 202x118mm
crop would otherwise be printed clipped.

The margin is there because the printable area is narrower than the preset's
nominal 100x150mm, and anything reaching the edge loses it. That showed up three
times: a 97x129mm crop scaled up to fill the nominal area, a 102x114mm one
scaled down to exactly 100mm wide, and a 98.3mm-wide one sent untouched — all
three came out with the sides shaved. 3% is the same figure `server.py` uses for
the phone, where it prints clean.

`fit_label.py` never enlarges. A crop smaller than the safe area keeps its own
size and is only centred, so the placement stops depending on where the vendor
filter decides to put it. Adjust the figure with `--margin` if the roll changes.

## Printer troubleshooting

The thermal printer occasionally re-enumerates on USB under a different descriptor —
alternating between `usb:///LABEL-9X20?serial=…` and
`usb://Printer/POS%20Label%20Printer?serial=…`. When that happens the queue's device
URI no longer matches the device, CUPS gets stuck on `connecting-to-device`, and the
printer shows as offline. Power-cycling the printer does not help; the URI is what
is wrong.

```bash
magic --fix
```

It detects the real URI via `lpinfo -v`, repoints the queue with `lpadmin`, and
preserves queued jobs using `cupsdisable --hold` / `cupsenable --release` — the held
job prints once the queue is corrected, so nothing needs to be re-sent.

| Flag | Effect |
|---|---|
| `--hard` | Also kill the wedged USB backend and restart cupsd (asks for sudo) |
| `--purge` | Discard the queue instead of preserving it |

`--fix` also rewrites the label geometry on the printer itself. This is a TSPL
printer, so `SIZE` and `GAP` live in its own memory rather than on the Mac, and
they are lost when it sits unplugged for a few weeks. The printer then prints
into a smaller area: output is clipped and two jobs land on the same label,
while everything on the Mac still checks out — which is exactly what made it so
hard to place in Oct 2026. Rewriting them only stores settings, so it costs no
label and runs on every `--fix`, including when nothing else needed fixing. The
values come from `LABEL_SIZE_MM` / `LABEL_GAP_MM` at the top of the script;
change them if the roll changes.

If output is still misaligned afterwards, the next step is the `GAPDETECT`
command, which measures the gap itself and consumes a couple of labels.

Plain `magic` rewrites them too, but only when it actually produced crops —
that is, right before a print session. There are two identical printers sharing
the same factory serial, so there is no way to tell which one is plugged in or
how long it sat without power; rewriting costs a few seconds, no label, and
removes the chance of finding out from a clipped print. It is skipped when a
job is already pending, so nothing piles up while a printer is disconnected.

Plain `--fix` runs without sudo (`lpadmin`, `cupsdisable` and `cupsenable`
authenticate locally for members of `_lpadmin`) and only escalates to `--hard` on its
own if the printer is still stuck afterwards.

The underlying cause is likely electrical: the printer sits behind a USB hub chain,
and the current spike when the thermal head fires resets the device mid-job.
Plugging it straight into the Mac, or into a powered hub, reduces how often it
happens.

## Web service (print from the phone)

`server.py` runs the same detection without needing the Mac: open the page on
your phone, pick the PDF the carrier gave you, and it returns the crops at
label size, ready to open in a Bluetooth label app.

This exists because the cropping is the part that matters and it used to live
only on the Mac — Bluetooth solves printing from the phone, not cropping.

Dependencies are pinned. Without pins the server installed PyMuPDF 2.0 while
development ran 1.27, and 2.0 pulls `pymupdf_layout`, `pymupdf4llm` and
`onnxruntime` — around 114 MB of OCR and ML this app never calls, telemetry
included. Pinning cut the image from 639 MB to 415 MB and silenced the
startup errors.

### First install

```bash
git clone https://github.com/brunomartins84/thermal-label-cropper.git /var/www/pdf-label
cd /var/www/pdf-label
docker build -t pdf-label .
docker run -d --name pdf-label --restart unless-stopped \
  -p 127.0.0.1:8000:8000 \
  --read-only --tmpfs /tmp:rw,noexec,nosuid,size=256m,mode=1777 \
  --cap-drop ALL --security-opt no-new-privileges:true \
  --memory 512m --pids-limit 128 \
  --health-cmd "python -c \"import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/').read()\"" \
  --health-interval 30s --health-timeout 5s --health-retries 3 \
  --health-start-period 10s \
  pdf-label
sudo cp deploy/nginx.conf /etc/nginx/sites-available/pdf-label
sudo ln -s /etc/nginx/sites-available/pdf-label /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

`docker-compose.yml` describes the same container, but production does not use
it: the live one was started with the `docker run` above. Do not run
`docker compose up` next to it, since both want the name `pdf-label` and port 8000.

### Updating

Pushing to GitHub does not update the server. Any change to `detector.py`,
`server.py`, `requirements.txt` or the `Dockerfile` needs a manual deploy:

```bash
cd /var/www/pdf-label
git pull --ff-only
docker tag pdf-label:latest pdf-label:rollback
docker build -t pdf-label .
docker stop pdf-label && docker rm pdf-label
```

Then repeat the `docker run` from the first install and check that
`docker ps` reports it as `healthy`. If it does not come up, go back to the
previous image and repeat the `docker run`:

```bash
docker rm -f pdf-label
docker tag pdf-label:rollback pdf-label:latest
```

### How it is locked down

The container binds to `127.0.0.1:8000` only, so nginx on the host is the one
thing facing the internet. It runs as an unprivileged user with a read-only
filesystem, all capabilities dropped and `no-new-privileges`; the only writable
path is a 256 MB tmpfs at `/tmp` holding the crops, which disappears with the
container. Memory and PID limits are there because rendering a PDF is the
expensive step and the input comes from outside.

`deploy/pdf-label.service` is the systemd alternative if you would rather run it
straight on the host without Docker.

`deploy/nginx.conf` is the live site at `etiqueta.undershows.com.br`, HTTP only —
`certbot --nginx` adds the TLS block and the redirect itself, and pointing
`ssl_certificate` at a file that does not exist yet would make `nginx -t` fail
before certbot ever runs. It is behind basic auth: create the password file first, or `nginx -t` fails on
purpose rather than serving an open PDF renderer.

```bash
sudo htpasswd -c /etc/nginx/.htpasswd-pdf-label your-user
```

`client_max_body_size` must stay at or above `MAX_UPLOAD` in `server.py`, or
uploads die with a 413 before reaching the app.

Crops are written to a random directory under `/tmp` and swept after two hours;
there is no database and nothing is kept. Uploads are capped at 25 MB and 20
pages, and the download route rejects anything that is not a 16-hex token plus
a bare filename.

Crops come out already shaped like the label: a 100x150mm page with the content
centred, rotated when that fits better, and a 3% safety margin. The Android app
stretches whatever it is given to fill the label rather than scaling to fit, so
handing it something with the label's own proportions makes that stretch a
no-op. This matters beyond looks — a 1D barcode survives being stretched
because the scanner reads ratios between bars, but a QR code needs square
modules and can stop scanning at the carrier's counter.

When detection is not confident — a single block covering most of the page —
the service has no manual fallback like the CLI does, so it returns the whole
page and says so.

## Project structure

```
crop_web.py   # CLI entry point and page processing logic
detector.py   # image- and pixel-based block detection (no Flask dependency)
app.py        # browser fallback UI (Flask)
server.py     # web service: upload a PDF, get the crops back
deploy/       # systemd unit and nginx site for server.py
fit_label.py  # scales/rotates a crop onto the label before printing
magic         # zsh wrapper: crop, print, printer recovery
```
