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

import functools
import queue
import threading
import time
from io import BytesIO
from urllib.parse import unquote, urljoin, quote

import requests
from icecream import ic
from PIL import Image
from telnetlib3 import telnetlib
from rich import print

import LMSTools

import traceback
from . import events, util, discovery
#import events, util, discovery

ic.configureOutput(includeContext=True)

MAX_BACKOFF = 60


def command_string(string, query=False):
    if query:
        string = string + " ?"
    return string + "\r\n"

@functools.lru_cache(maxsize=128)
def get_track_art(base_url: str, trackID: str, adjuster: util.ImageAdjuster):
    """ Get the art for a track ID. """
    url = urljoin(base_url, f"music/{trackID}/cover.jpg")
    ic(url)
    resp = requests.get(url, timeout=(5, 10))
    if resp.status_code == requests.codes["ok"]:
        img = Image.open(BytesIO(resp.content))
    else:
        img = util.get_internal_art("questionmark.jpg")

    return adjuster.adjustImage(img)

class MonitorEndedEvent:
    pass

class PlayerMonitor(threading.Thread):
    def __init__(self, player: LMSTools.LMSPlayer, queue: queue.Queue, adjuster: util.ImageAdjuster, login=None, password=None):
        super().__init__()
        # ic(player_id, server, login, password)
        self.player = player
        self.player_id = player.ref
        self.server = player.server
        self.queue = queue
        self.login = login
        self.password = password
        self.adjuster = adjuster

        self.backoff = 1
        self.closed = False

        self.base_url = f"http://{player.server.host}:{player.server.port}"

        self.artcache = util.LruCache(64)

        self.tn: telnetlib.Telnet | None = None

        self.daemon = True

    def get_line(self):
        try:
            line = self.tn.read_until(b"\n")
            if line:
                return line.decode("utf-8").strip()
            raise EOFError
        except AttributeError as e:
            # This is where we end up when the telnet session has been closed by another
            # thread.   Doesn't quite seem right, but it's what happens.
            raise ConnectionError("Closed") from e

    def send_line(self, line):
        ic(line)
        self.tn.write(bytes(line, "ascii"))

    def get_track_art(self, trackid):
        return get_track_art(self.base_url, trackid, self.adjuster)

    def clear_art_cache(self):
        get_track_art.cache_clear()

    def get_current_art(self):
        """
        Get the art for the currently playing track.

        Useful for when you're receiving from a streaming service.
        """
        url = urljoin(self.base_url, f"music/current/cover.jpg?player={self.player_id}")
        resp = requests.get(url, timeout=(5, 10))
        if resp.status_code == requests.codes["ok"]:
            img = Image.open(BytesIO(resp.content))
        else:
            img = util.get_internal_art("questionmark.jpg")

        return self.adjuster.adjustImage(img)

    def get_art(self, data) -> tuple[int, Image.Image]:
        # Get the artwork
        # First, gather some information about the track
        trackid = data.get("id")
        albumid = data.get("album_id")
        coverart = data.get("coverart")
        artid = (albumid, coverart)

        # if we've got a trackid, and these other things, look it up in the caches.
        if trackid:
            # First check the artcache, which is indexed by album_id and coverart, the artid
            art = self.artcache.get(artid) if albumid and coverart else None

            # If not there, get it from the track cache
            if not art:
                art = self.get_track_art(trackid)
                if albumid and coverart:
                    self.artcache[artid] = art
            trackid = int(trackid)
        else:
            # Otherwise, just go get the info the current track for this player
            trackid = -1
            art = self.get_current_art()
        return (trackid, art)

    def get_cli_port(self):
        """ Retrieve the CLI port number from the server.   Use the jsonrpc web interface. """
        port = int(self.server.get_setting("plugin.cli:cliport"))
        return port

    def run(self):
        while not self.closed:
            ic()

            # Try to connect with the server.  If not successful, try again,
            # but backoff exponentially for up to MAX_BACKOFF seconds
            try:
                # Get the CLI port
                print(f"Getting CLI Port: {self.server.host}")
                cli_port = self.get_cli_port()

                print(f"Connecting to {self.server.host}:{cli_port}")
                self.tn = telnetlib.Telnet(self.server.host, cli_port)

                if self.login:
                    self.send_line(command_string(f"login {self.login} {self.password}"))

                self.backoff = 1            # Reset the backoff time
                print(f"Connection complete with {self.server.host}")
            except Exception as e:
                #print(e)
                print(f"Could not make connection.  Backing off for {self.backoff} seconds")
                img = util.get_internal_art("lyrion-question.jpg")
                img = self.adjuster.adjustImage(img)
                event = events.PlayEvent(events.EventType.PLAY, -1, -1, img)
                self.queue.put(event)
                time.sleep(self.backoff)
                self.backoff = min(MAX_BACKOFF, self.backoff * 2)
                continue

            try:
                # Build the subscribe command, and send it.
                # Adds a few extra tags in, for fun
                subscribe_cmd = f"{self.player_id} status - 1 tags:ejl subscribe:15"
                self.send_line(command_string(subscribe_cmd))
                subscribe_quoted = quote(subscribe_cmd.strip(), safe=" ")

                # Receive the status lines from the server, parse them, and do the stuff
                while not self.closed:
                    # Get the line, and strip it down
                    line = self.get_line()

                    try:
                        # Check to make user it's a valid line
                        if not line.startswith(subscribe_quoted):
                            print(f"Unexpected line: {line}")
                            continue

                        # Remove the command, and any extra spaces.
                        data_line = line.removeprefix(subscribe_quoted).lstrip()
                        if not data_line:
                            print("Empty line -- restarting")
                            time.sleep(self.backoff)
                            break

                        # Make a dictionary
                        data = dict([unquote(x).split(":", 1) for x in data_line.split(" ")])
                        # ic(data)

                        trackid, art = self.get_art(data)

                        p = events.PlayEvent(events.EventType(data["mode"]), trackid, int(data["mixer volume"]), art)
                        self.queue.put(p)
                    except (ValueError, KeyError) as e:
                        print(f"Problem with {line}: {e}")

            except (EOFError, ConnectionResetError) as e:
                # self.queue.put(MonitorEndedEvent)
                print(f"Connection ended, retrying: {e}, {type(e)}")
                #traceback.print_exc(e)
            except ConnectionError as e:
                # self.queue.put(MonitorEndedEvent)
                print(f"Other connection error: {e}")
                #traceback.print_exc(e)
            finally:
                if self.tn:
                    self.tn.close()
                    self.tn = None
                ic()
        ic("Ending")


    def close(self):
        ic()
        self.closed = True
        if self.tn:
            self.tn.close()
            self.tn = None
        ic()


if __name__ == "__main__":
    q = queue.Queue()
    servers = discovery.discover_lms()
    plr = util.get_player(servers, "d8:3a:dd:55:b2:c9")
    mon = PlayerMonitor(plr, q, util.ImageAdjuster(1.0, 1.0, 64))
    mon.start()

    for _ in range(20):
        thing = q.get()
        print(thing)

    mon.close()
    ic()

