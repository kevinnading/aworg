"""Starting and inspecting an Aworg."""

from __future__ import annotations

from typing import Any

import argparse
import socket
import sys
from pathlib import Path

from . import auth
from . import stopping
from .install import describe, install, is_installed
from .paths import Paths, resolve_home
from .secrets import SecretStore


def new_password(paths: Paths) -> str:
    """Make one, write down its hash, and hand back the only copy.

    The only copy, and that is the point of hashing it: what goes in the
    store cannot be turned back into this string, so this is the one moment
    it exists. See auth.py.
    """
    fresh = auth.generate()
    auth.store(SecretStore(paths.secrets_db), fresh)
    return fresh


def announcing(uvicorn: Any) -> Any:
    """uvicorn's Server, with something to say when it is asked to stop.

    Built here rather than at the top of the file because uvicorn is
    imported late on purpose -- `aworg home` should not pay to load a web
    server -- and a subclass cannot be written before its base exists.

    Ctrl-C used to be silent. uvicorn's log level is at warning so its
    interface stays out of the owner's way; the shutdown then takes a moment
    for connections to close and programs to stop, and nothing appeared in
    between. A server that says nothing while stopping is a server that
    looks hung, and the reasonable answer to a hung server is to press
    Ctrl-C again -- which is the one thing that makes it worse, because
    uvicorn reads the second as force quit and abandons the rest.
    """

    class Server(uvicorn.Server):
        def handle_exit(self, sig: int, frame: Any) -> None:
            # First, and before uvicorn does anything about the signal. The
            # endless responses watch this and end themselves, so there is
            # nothing left for the graceful timeout to cancel -- which is
            # what turned a clean stop into a page of traceback. The
            # lifespan's shutdown would be far too late: uvicorn cancels
            # what is still running before it ever gets there.
            stopping.asked_to_stop()
            if self.should_exit:
                # The second one. uvicorn is about to give up on the
                # graceful path, so say what that costs rather than letting
                # it look like the same thing happening faster.
                print("\nForcing. Programs the Resident started may keep "
                      "running.", flush=True)
            else:
                print("\nShutting down...", flush=True)
            super().handle_exit(sig, frame)

    return Server


def confirm(question: str) -> bool:
    """A yes from whoever is at the terminal. Nobody there is a no."""
    if not sys.stdin.isatty():
        return False
    try:
        return input(question).strip().lower() in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def ask_workspace(paths: Paths) -> Path | None:
    """Where the Living Workspace goes, asked of whoever is installing.

    Enter keeps the default. With nobody at the terminal -- a script, a
    pipe -- the default is taken and said, rather than waiting on a
    question nobody will answer. None means they gave up (Ctrl-C).
    """
    default = paths.workspace
    if not sys.stdin.isatty():
        return default
    print("The Living Workspace is where your Resident builds things.")
    while True:
        try:
            answer = input(f"Where should it be? [{default}] ").strip()
        except KeyboardInterrupt:
            return None
        except EOFError:
            # isatty() can say yes on Windows with nobody there to answer;
            # no answer is the default.
            print()
            return default
        if not answer:
            return default
        chosen = Path(answer.strip('"').strip("'")).expanduser()
        if not chosen.is_absolute():
            chosen = Path.cwd() / chosen
        chosen = chosen.resolve()
        if chosen.exists() and not chosen.is_dir():
            print(f"{chosen} is a file, not a folder. Another place?")
            continue
        if chosen.is_dir() and any(chosen.iterdir()):
            print(f"{chosen} already has things in it. They will be left as they are.")
        return chosen


def port_in_use(host: str, port: int) -> bool:
    """Whether something already holds that port.

    Asked before uvicorn is started, because uvicorn's way of answering is
    an OSError and a stack trace, and the commonest reason for it is the
    least alarming one: an Aworg is already running.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if sys.platform != "win32":
            # The option uvicorn sets, so that this asks the same question
            # uvicorn is about to. Windows is excluded deliberately: there
            # SO_REUSEADDR lets a second socket bind over a live one, which
            # would make every port look free.
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="aworg",
        description="AWORG - Autonomous Workspace Organism",
    )
    parser.add_argument(
        "--home",
        help="Where this Aworg lives (default: $AWORG_HOME, or ~/.aworg)",
    )
    commands = parser.add_subparsers(dest="command")

    start = commands.add_parser(
        "start",
        # It prints the address rather than opening anything. Opening a
        # browser is per-OS work, and a promise in the help text that the
        # program does not keep is worse than no promise.
        help="Start the Aworg and print where its interface is",
    )
    start.add_argument("--host", default="127.0.0.1")
    start.add_argument("--port", type=int, default=8420)
    start.add_argument(
        "--no-password", action="store_true",
        help="Serve the interface without a password. Only on this machine "
             "(127.0.0.1): elsewhere it would be an open shell.",
    )

    for name, help_text in (
        ("install", "Create this Aworg: its home, its databases, and the "
                    "skills, personas and capabilities AWORG ships"),
        # The old name for it, kept because it is in the docs and in
        # people's shell history, and because an installer that tells you
        # off for using last month's word is not a good first impression.
        ("init", "The same as install"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument(
            "--workspace",
            help="Use this directory as the Living Workspace, rather than "
                 "workspace/ under the home. Made if it does not exist; "
                 "nothing already in it is touched.",
        )
        command.add_argument(
            "--with",
            dest="also",
            action="append",
            metavar="NAME",
            help="Also install a capability that is not installed by "
                 "default, such as chromium. May be given more than once.",
        )
        command.add_argument(
            "--force",
            action="store_true",
            help="Put every shipped skill, persona and capability back the "
                 "way it shipped, discarding changes made to them here.",
        )

    get = commands.add_parser(
        "get", help="Install a skill, tool or persona from the AWORG store",
    )
    get.add_argument(
        "name", metavar="TYPE/NAME",
        help="skills/NAME, tools/NAME or personas/NAME. A bare NAME works "
             "when only one type has it.",
    )
    get.add_argument("--version", help="A specific version, rather than the latest")
    get.add_argument("--store", help="Another store (default: $AWORG_STORE, or https://aworg.com)")
    get.add_argument(
        "--yes", action="store_true",
        help="Install a tool without asking first",
    )

    commands.add_parser("home", help="Print this Aworg's home directory")
    commands.add_parser(
        "password",
        help="Set a new password for the owner interface, and print it",
    )

    args = parser.parse_args(argv)
    paths = Paths(resolve_home(args.home))

    if args.command == "home":
        print(paths.home)
        return 0

    if args.command == "password":
        paths.ensure()
        fresh = new_password(paths)
        print("A new password for this Aworg's interface:")
        print()
        print(f"    {fresh}")
        print()
        print("Anyone signed in has been signed out.")
        return 0

    if args.command == "get":
        from . import packages

        store = packages.store_url(args.store)
        try:
            record = packages.lookup(args.name, store)
            if args.version and args.version not in {v["version"] for v in record.get("versions", [])}:
                raise packages.GetError(f"{record['name']} has no version {args.version}.")
            if not record.get("latest"):
                raise packages.GetError(f"{record['name']} has no version to install.")
            print(f"{record['id']} {args.version or record['latest']} by {record['owner']}")
            print(f"    {record['summary']}")
            if record["type"] == "tool":
                # Said every time, because it is true every time. A tool is
                # code that joins this process with everything the Resident
                # can reach -- and "anything you install runs as AWORG" is
                # the design, not an oversight to apologise for.
                print()
                print("A tool runs as this Aworg: your files, your shell, your network.")
                print(f"Read it first:  {record['url']}")
                if not args.yes:
                    if not sys.stdin.isatty():
                        print("Not installed. Add --yes to install a tool without being asked.",
                              file=sys.stderr)
                        return 1
                    try:
                        answer = input("Install it? [y/N] ")
                    except EOFError:
                        # isatty() can say yes on Windows when there is no
                        # one there to answer; no answer is a no.
                        answer = ""
                    if answer.strip().lower() not in ("y", "yes"):
                        print("\nNot installed.")
                        return 1
            paths.ensure()
            version, data = packages.download(record, store, args.version)
            print()
            print(packages.describe(packages.install(paths, record, version, data)))
        except packages.GetError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        return 0

    if args.command in ("install", "init"):
        first = not is_installed(paths)
        force = args.force
        if not first and not force:
            print(f"There is already an Aworg at {paths.home}.")
            if not confirm("Overwrite it? The conversation, connections and "
                           "password are kept. [y/N] "):
                print("Left as it was.")
                return 0
            force = True
        workspace = args.workspace
        if workspace is None and (first or not args.force):
            workspace = ask_workspace(paths)
            if workspace is None:
                print("\nNot installed.")
                return 1
            if workspace == paths.workspace:
                # Kept as it is, not chosen: no pointer written, so the
                # default stays "workspace/ under the home" wherever the
                # home goes, exactly as an install that never asked.
                workspace = None
        print(describe(install(paths, force=force,
                               workspace=workspace,
                               also=args.also or ())))
        print()
        print("Start it with:  aworg start")
        return 0

    if args.command == "start" or args.command is None:
        host = getattr(args, "host", "127.0.0.1")
        port = getattr(args, "port", 8420)

        # Asked before anything is installed or created, so that a port
        # collision costs nothing and leaves nothing half done.
        if port_in_use(host, port):
            print(f"Port {port} is already in use on {host}.", file=sys.stderr)
            print(file=sys.stderr)
            print(
                f"If that is an Aworg, it is at  http://{host}:{port}",
                file=sys.stderr,
            )
            print(
                f"If it is something else:       aworg start --port {port + 1}",
                file=sys.stderr,
            )
            return 1

        # Starting is not installing. Making an Aworg asks questions --
        # where its workspace goes, to begin with -- and a start that
        # answered them silently would make the choice for the owner.
        if not is_installed(paths):
            print(f"There is no Aworg at {paths.home} yet.", file=sys.stderr)
            print(file=sys.stderr)
            home = f" --home {args.home}" if args.home else ""
            print(f"Make one with:  aworg{home} install", file=sys.stderr)
            return 1
        paths.ensure()

        import uvicorn

        from .server import create_app

        # Made on first start rather than at install, so that an Aworg
        # installed months ago and started today still gets one -- and so
        # that the moment it is printed is the moment somebody is looking
        # at a terminal waiting for an address.
        open_door = getattr(args, "no_password", False)
        if open_door and host not in ("127.0.0.1", "localhost", "::1"):
            print("--no-password is only allowed on 127.0.0.1. Anywhere else a")
            print("Resident with shell access and no password is an open shell.")
            return 2

        fresh = None
        if not open_door and not auth.is_set(SecretStore(paths.secrets_db)):
            fresh = new_password(paths)

        print(f"AWORG home     {paths.home}")
        print(f"Interface      http://{host}:{port}")
        if open_door:
            print("Password       off (this machine only)")
        elif fresh:
            print(f"Password       {fresh}")
        print()
        if fresh:
            print("That password is shown once and is not stored in a form")
            print("anything can read back. If it is lost:  aworg password")
            print()
        print("Open that address in a browser.")
        # Said plainly, because the difference is the whole security model:
        # on loopback the only things that can reach this are already
        # running as the owner, and on any other address that is no longer
        # true. Not a warning -- binding wider is a legitimate thing to do
        # and the password is what makes it so -- but it should be a
        # decision somebody made rather than one they discover.
        if host not in ("127.0.0.1", "localhost", "::1"):
            print()
            print(f"Reachable from the network on {host}. The password is all")
            print("that stands in front of a Resident with shell access, so")
            print("keep this on a network you trust.")
        print()
        # The address is decided here, so it is told here. An application
        # the Resident starts is given this to report to, and AWORG cannot
        # work it out from the inside -- a server does not know what anyone
        # called it.
        # Built here rather than left to uvicorn.run, which is exactly this
        # and throws the Server away. Keeping it is what lets the last line
        # below tell a clean stop from a forced one.
        config = uvicorn.Config(
            create_app(paths, address=f"http://{host}:{port}",
                       password=not open_door),
            host=host, port=port, log_level="warning",
            # Why one Ctrl-C was not enough.
            #
            # uvicorn's default here is None, meaning wait for every open
            # connection forever. Two of AWORG's endpoints never close on
            # their own -- the Activity feed is `while True: await
            # queue.get()`, and the turn stream lives as long as the turn --
            # so an owner with the interface open in a browser had a server
            # that began shutting down and then waited on a connection that
            # was never going to end. The only way out was a second Ctrl-C,
            # which is uvicorn's force quit and skips the rest of shutdown.
            #
            # Three seconds: long enough for a real request to finish, short
            # enough that stopping an Aworg feels like stopping anything
            # else. Past it, uvicorn cancels what is left, the generators'
            # finally blocks run, and the lifespan shutdown proceeds
            # normally -- so the programs the Resident started are still
            # stopped properly.
            timeout_graceful_shutdown=3,
        )
        server = announcing(uvicorn)(config)
        try:
            server.run()
        except KeyboardInterrupt:
            # **Not** how the shutdown happens. uvicorn installs its own
            # handler for SIGINT, sets should_exit, and unwinds gracefully
            # on its own -- by the time anything arrives here, that has
            # already finished.
            #
            # This is here because of what uvicorn does *afterwards*: having
            # shut down because of a signal, it restores the original
            # handler and re-raises the signal, so the process exits the way
            # a program interrupted by Ctrl-C conventionally does. With the
            # default handler back in place that is a KeyboardInterrupt, and
            # an owner who pressed Ctrl-C got a stack trace at the end of a
            # shutdown that had in fact gone perfectly.
            pass

        if server.force_exit:
            # A second Ctrl-C, which uvicorn treats as "stop arguing and
            # quit". The graceful path was abandoned part way, so this must
            # not claim otherwise -- the Resident's programs may still be
            # running, and saying so is the difference between a message and
            # a reassurance.
            # The cost was already named when the second Ctrl-C arrived, so
            # this is only the full stop.
            print("AWORG was forced to stop.")
        else:
            # The lifespan has run: the followers are cancelled, the log is
            # written, and the Resident's programs are stopped.
            print("AWORG stopped.")
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
