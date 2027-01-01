# hifiberry-soloist-wrapper

Runs Spotify Soloist as a Spotify Connect endpoint on HiFiBerryOS and
bridges its local WebSocket API to audiocontrol, providing metadata,
artwork, queue and transport control through the same interface every
other player uses.

This package does not contain the Spotify Soloist binary, which may not be
redistributed. It is downloaded from Spotify on first use (`soloist-fetch`),
and each user must supply their own Soloist API key from the Spotify for
Developers dashboard, entered through the WebUI and stored in ConfigDB. A
Spotify Premium account is required.

## Volume

The Spotify app and HiFiBerryOS control one volume, the device volume.
`start-soloist` runs Soloist with `--volume-passthrough`, so Soloist plays at
full level and only reports the slider of the Spotify app. `soloist-bridge`
applies it to audiocontrol's volume, and reports changes made elsewhere (WebUI,
AirPlay) back to Spotify, while this device is the active Spotify Connect
device. When it becomes active, the device volume wins: the slider moves, not
the speaker.

`~/.local/share/soloist/volume-mode` says which mode the running Soloist was
started in, `passthrough` or `software`.

## Known limitations

- **No outbound HTTPS, no Soloist.** `soloist-fetch` downloads the Soloist
  binary from Spotify's CDN over HTTPS on first install, and the installed
  build stops authenticating 90 days after it was fetched unless
  `soloist-update` can reach the same CDN to refresh it. A device without
  outbound HTTPS access can therefore neither install Soloist nor keep an
  existing install working past that 90-day window.
- **The API key is visible in `/proc/<pid>/cmdline`.** Soloist takes its API
  key only as a command-line argument (`start-soloist`'s only input path for
  it), so any local user who can read `/proc/<pid>/cmdline` for the running
  `soloist` process can recover the key. This is a documented, accepted
  risk, not a bug: the key is never written to a service unit, environment
  file, or log, and the local-user threat model is the same one every other
  process-argument secret on the device already accepts.
- **No volume sync without a device volume control.** On a card without one,
  with a Soloist build older than 2.1.0, or if audiocontrol does not answer
  within 60 seconds when Soloist starts, Soloist adjusts the volume in
  software and the slider in the Spotify app is independent of the device
  volume (see [Volume](#volume)).
- **`/api/soloist/command` does not 404.** No nginx location proxies it, so an
  unmatched request falls through to the WebUI SPA's catch-all: `GET` answers
  200 with the app's `index.html`, `POST` answers 405. It never reaches
  audiocontrol's private transport channel regardless -- there is no
  `proxy_pass` for it at all, and `/etc/hifiberry/auth.d/soloist-auth.json`'s
  `default_tier` independently classifies anything under `/api/soloist` not
  explicitly listed as `ok` as `risky`. Safety here does not rest on the
  status code being 404; confirmed on a real device (Task 7).
- **`apt remove` does not remove the player from the WebUI.** debhelper
  registers every file this package installs under `/etc/` as a conffile, so
  a plain `apt remove hifiberry-soloist-wrapper` leaves the ACR, WebUI,
  auth-tier and config-server descriptors in place and the Soloist card
  keeps showing in the WebUI. `apt purge` removes them. This is standard
  Debian/debhelper conffile semantics, applied the same way across this
  project, not a bug specific to this package -- it is intentionally left
  as-is rather than special-cased. Either way, the downloaded Soloist binary
  and the paired Spotify session under `$HOME` survive, which *is*
  intended: reinstalling (after `remove` or `purge`) must not force
  re-pairing.
