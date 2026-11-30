# vim: set et sw=4 sts=4 fileencoding=utf-8:
#
# Copyright 2025-2026, Eric Koldinger, All Rights Reserved.
# kolding@washington.edu
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
#     * Redistributions of source code must retain the above copyright
#       notice, this list of conditions and the following disclaimer.
#     * Redistributions in binary form must reproduce the above copyright
#       notice, this list of conditions and the following disclaimer in the
#       documentation and/or other materials provided with the distribution.
#     * Neither the name of the copyright holder nor the
#       names of its contributors may be used to endorse or promote products
#       derived from this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.

import argparse
import contextlib
import importlib.metadata
import itertools
import signal
import threading
import time
import zoneinfo
from pathlib import Path
from queue import Queue
from types import SimpleNamespace
from typing import Optional

import nmcli
import rich.traceback
import watchfiles
from pid import PidFile
from PIL import Image, ImageColor
from rich.console import Console

from . import (defaults, discovery, events, lms_monitor, qrcodes,
               screensaver, statemachine, transitions, util, display)
from .Screensavers import polar, analog, digital, covers

rich.traceback.install()
args: argparse.Namespace

monitor: Optional[lms_monitor.PlayerMonitor] = None
state_machine: Optional[statemachine.StateMachine] = None
config: SimpleNamespace

from icecream import ic

ic.configureOutput(includeContext=True)
# ic.disable()

__version__ = "Unknown"
with contextlib.suppress(importlib.metadata.PackageNotFoundError):
    __version__ = importlib.metadata.version("lmsdisplay")

event_q = Queue()

TIMEOUT_DEF = 20    # 20 second timeout.   Screen should flush at 30

def handle_sighup(_signum, _frame):
    reload_config()

def reload_config():
    """ Receive a SIGHUP and reload the configuration file and command line. """
    global args, config
    print("Reloading Configuration")
    args, config = process_cmdline()

    # clear the cache on getArt so we get changes to images immediately
    if monitor:
        monitor.clear_art_cache()

    # Stop the statemachine.
    event_q.put(events.PlayEvent(events.EventType.END))

def handle_quit(signum, _frame):
    print(f"Received {signal.Signals(signum).name}")
    if state_machine:
        state_machine.stop()
    if monitor:
        monitor.close()

def watch_config(configfile):
    c = Path(configfile).absolute()

    def filter_for_config(change: watchfiles.Change, path: str) -> bool:
        return Path(path) == c and change in [watchfiles.Change.added, watchfiles.Change.modified]

    # watch the parent directory because if the config file is "changed", it may Automatically
    # be deleted, and then readded.   This causes subesquent changes to be lost
    for _ in watchfiles.watch(c.parent, watch_filter=filter_for_config):
        reload_config()

WIFISELECT_CONN_NAME = "wifiselect-hotspot"
WIFI_INTERFACE = "wlan0"
SETUP_SSID = "LMSCoverSetup"

class RotatingDisplay:
    def __init__(self, display, images):
        ic(images, len(images))
        self.images = itertools.cycle(images)
        self.next_change = time.monotonic()
        self.last_image = None
        self.display = display

    def update(self):
        now = time.monotonic()
        if now > self.next_change:
            art, delay = next(self.images)

            if self.last_image and art != self.last_image:
                self.display.transition(self.last_image, art, transitions.TransitionTypes.Fade, 10)
            else:
                self.display.show_artwork(art)

            self.last_image = art
            self.next_change = time.monotonic() + delay
        else:
            # self.display.show_artwork(self.last_image)
            self.display.refresh()

def check_connection(dis):
    """
    Check to see if we're running on the wifiselect hotspot.

    If the current connection is the wifiselect hotspot, run a rotating display
    that shows a WiFi QRCode for the hotspot, and an image of the WiFi logo.
    """
    nmcli.disable_use_sudo()
    if not args.check_conn:
        return

    qr = qrcodes.generate_wifi_qrcode(SETUP_SSID, config.image_size)
    logo = util.get_internal_art("wifi.jpg").resize((config.image_size, config.image_size), resample=Image.Resampling.NEAREST)

    rd = RotatingDisplay(dis, [(qr, 10), (logo, 5)])
    while True:
        conns = nmcli.connection.show_all(active=True)
        # Find the active wifi connection
        for c in conns:
            if c.conn_type == "wifi" and c.name != WIFISELECT_CONN_NAME:
                ic(c.name, c.conn_type)
                return

        time.sleep(1)
        rd.update()


def check_player(display):
    """
    Check to see if we're in need of configuration.

    Configuration need is assumed if either the player has not been specified, or
    the specified player cannot be found.
    """
    if not args.check_player:
        return

    qr = qrcodes.generate_config_qrcode(WIFI_INTERFACE, config.image_size)
    logo =  util.get_internal_art("configure.jpg").resize((config.image_size, config.image_size), resample=Image.Resampling.NEAREST)

    rd = RotatingDisplay(display, [(qr, 10), (logo, 5)])

    while True:
        with contextlib.suppress(util.PlayerNotFoundError):
            servers = discovery.discover_lms()
            if servers and config.player:
                player = util.get_player(servers, config.player)
                if player:
                    return

        time.sleep(1)
        rd.update()
        servers = discovery.discover_lms()

def process_cmdline() -> tuple[argparse.Namespace, SimpleNamespace]:
    parser = argparse.ArgumentParser("Display album art from Lyrion Music Server")
                                           # formatter_class=argparse.RawTextHelpFormatter)
    parser.suggest_on_error = True

    parser.add_argument("--config", dest="config", default=None, type=Path, required=True, help="Load configuration from file")
    parser.add_argument("--check-conn", action=argparse.BooleanOptionalAction, default=True, help="Check the connection")
    parser.add_argument("--check-player", action=argparse.BooleanOptionalAction, default=True, help="Check the player configuration")
    parser.add_argument("--watch-config", action=argparse.BooleanOptionalAction, default=True, help="Automatically watch the config file for changes")
    parser.add_argument("--debug", action=argparse.BooleanOptionalAction, default=False, help="Enable icecream debugging messages")
    parser.add_argument("--version", "-v", action="version", version=__version__)

    args = parser.parse_args()

    conf = util.loadtoml(args.config, defaults.defaults)

    return args, conf


def make_translist(names):
    return [transitions.TransitionTypes(x) for x in names]

def init_display():
    x = y = config.image_size
    size = (x, y)
    trans_list = make_translist(config.transitions)
    match config.drivers.driver:
        case "flaschen":
            return display.FlashenDisplay(trans_list, config.transition_frames, config.transition_fps, size, config.orientation, config.drivers.flaschen)
        case "internal":
            return display.InternalDisplay(trans_list, config.transition_frames, config.transition_fps, size, config.orientation, config.drivers.internal)
        case "emulated":
            return display.EmulatedDisplay(trans_list, config.transition_frames, config.transition_fps, size, config.orientation, config.drivers.internal)
        case _:
            raise ValueError(config.driver)

def init_saver(config, player, timezone, display, adjuster):
    saver: Optional[screensaver.ScreenSaver] = None

    if config.enable_screensaver:
        match config.screensavers.screensaver:
            case "covers":
                c = config.screensavers.covers
                saver = covers.CoversScreenSaver(display,
                                                 config.screensavers.brightness,
                                                 player.server,
                                                 c.display_time,
                                                 config.display_time,
                                                 adjuster)
            case "clock":
                c = config.screensavers.clock
                saver = digital.DigitalClockScreenSaver(display,
                                                        config.screensavers.brightness,
                                                        adjuster,
                                                        c.hour_format,
                                                        c.show_date,
                                                        c.font,
                                                        c.color,
                                                        timezone)
                                                        
            case "analog":
                c = config.screensavers.analog
                clock_config = {
                    "edge_color": ImageColor.getrgb(c.edge_color),
                    "hand_color": ImageColor.getrgb(c.hand_color),
                    "tick_color": ImageColor.getrgb(c.tick_color),
                    "edge_width": 2,
                    "hand_width": 2,
                }
                saver = analog.AnalogClockScreenSaver(display,
                                                      config.screensavers.brightness,
                                                      adjuster,
                                                      c.display_covers,
                                                      player.server,
                                                      timezone,
                                                      clock_config)
            case "polar":
                c = config.screensavers.polar
                saver = polar.PolarClockScreenSaver(display,
                                                    config.screensavers.brightness,
                                                    timezone,
                                                    adjuster,
                                                    c.show_seconds,
                                                    c.show_date,
                                                    c.show_dow,
                                                    c.show_time)
            case _:
                raise ValueError(config.screensavers.screensaver)
    return saver

def main():
    global args, config, monitor, state_machine
    args, config = process_cmdline()
    print(f"Running.   Version: {__version__}")
    if not args.debug:
        ic.disable()
    console = Console()

    signal.signal(signal.SIGHUP, handle_sighup)
    #signal.signal(signal.SIGTERM, handle_quit)
    #signal.signal(signal.SIGQUIT, handle_quit)

    if args.watch_config:
        threading.Thread(target=watch_config, args=(args.config,), daemon=True).start()

    with PidFile("lmsdisplay"):
        disp = init_display()

        backoff = 1

        while True:
            adjuster = util.ImageAdjuster(config.contrast_enhancement, config.color_saturation, config.image_size)
            tz = zoneinfo.ZoneInfo(config.timezone)

            check_connection(disp)
            check_player(disp)

            # Reset the transitions list
            # Redundant, but if we change the list on a corfiguration reload
            disp.set_transitions(make_translist(config.transitions))

            try:
                ic("Looking for servers")
                servers = discovery.discover_lms()
                plr = util.get_player(servers, config.player)
                print(f"Monitoring: {plr}")

                saver = init_saver(config, plr, tz, disp, adjuster)
                ic(saver)


                state_machine = statemachine.StateMachine(config, disp, plr, tz, adjuster, event_q, saver)
                monitor = lms_monitor.PlayerMonitor(plr, state_machine.queue, adjuster)
                monitor.start()

                backoff = 1

                state_machine.run()
                monitor.close()
            except Exception:
                console.print_exception()
                print(f"Backing off for {backoff}")
                time.sleep(backoff)
                backoff = min(backoff * 2, 30)


if __name__ == "__main__":
    main()
