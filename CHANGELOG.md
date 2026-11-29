# Changelog

What changed in each version of AWORG, newest first. 1.0.0 was the first
public release; this file starts after it.

## 1.0.1 — 2026-11-29

### New

- **Install from a zip.** An **Install zip** button sits beside **Get more**
  in the Skills and Capabilities panes and under the persona list. A zip is
  installed exactly as `aworg get` installs a store package, after a check
  that it really holds that kind of package. Each install is written to the
  Living Log.
- **Works under any path.** Behind a reverse proxy, AWORG now works at
  `https://example.com/aworg/` as well as at a domain or port of its own,
  with nothing to configure. Every address the interface uses is relative
  to the page.

### Changed

- **`aworg install` asks where the Living Workspace goes.** Enter keeps the
  default; `--workspace <path>` answers in advance. Run on an Aworg that
  already exists, it asks before overwriting it. Overwriting puts the shipped
  personas back and keeps the conversation, connections and password.
  `--force` overwrites without asking.
- **`aworg start` no longer installs.** On a home that was never installed it
  says so and stops: run `aworg install` first. Existing Aworgs are
  unaffected. The prepackaged downloads still need nothing: their launcher
  installs on the first run, then starts.
- **The sign-in is kept to its own path.** The session cookie is set for the
  path the interface is served at, not the whole domain, so two Aworgs on
  one domain keep their own sign-ins and neither cookie reaches anything
  else there.

### Fixed

- **Phone: nothing in the conversation widens the page.** A long path,
  address or line of code no longer makes the view wider than the screen;
  long words break and code blocks scroll in their own box.
- **Phone: the page itself never scrolls.** It was taller than the screen,
  so the top bar could scroll away into empty space. The open pane, the
  conversation and Settings still scroll inside it.
