"""Read pinned Git trees without checking out or running repository content."""
from __future__ import annotations

import configparser
from collections import OrderedDict
from functools import cached_property, lru_cache
import posixpath
import subprocess
from urllib.parse import urlparse

from fetch import ENV, PIN, git

BATCHES = OrderedDict()


def remote_pin(parent, remote, commit):
    if remote.startswith(("git@github.com:", "ssh://git@github.com/", "git://github.com/")):
        remote = "https://github.com/" + remote.split("github.com", 1)[1][1:]
    if remote.startswith(("./", "../")):
        remote = "https://github.com/" + posixpath.normpath(parent.split("@")[0] + "/" + remote)
    parsed = urlparse(remote)
    candidate = parsed.path.strip("/").removesuffix(".git") + "@" + commit
    if parsed.scheme == "https" and parsed.netloc == "github.com" and PIN.fullmatch(candidate):
        return candidate
    return None


class Tree:
    def __init__(self, cache, pin):
        self.cache = cache
        self.pin = pin
        self.repo, self.commit = pin.split("@")
        self.directory = cache / pin
        self._batch = None

    @cached_property
    def entries(self):
        if not self.directory.is_dir():
            return {}
        process = git(self.directory, "ls-tree", "-r", "-z", self.commit)
        if process.returncode:
            return {}
        entries = {}
        for record in process.stdout.rstrip(b"\0").split(b"\0"):
            if not record:
                continue
            key, path = record.split(b"\t", 1)
            mode, _, object_id = key.decode().split()
            entries[path.decode()] = (mode, object_id)
        return entries

    @cached_property
    def links(self):
        config = configparser.ConfigParser(interpolation=None)
        if self.regular(".gitmodules"):
            config.read_string(self.read(".gitmodules").decode())
        return {
            config[section]["path"]: config[section]["url"]
            for section in config.sections()
            if "path" in config[section] and "url" in config[section]
        }

    def regular(self, path):
        return self.entries.get(path, ("", ""))[0] in {"100644", "100755"}

    def object(self, path):
        return self.entries[path][1]

    @lru_cache(maxsize=8192)
    def read(self, path):
        if not self.regular(path):
            raise KeyError(path)
        if self._batch is None:
            if len(BATCHES) >= 4:
                next(iter(BATCHES)).close()
            self._batch = subprocess.Popen(
                ["git", "--git-dir", str(self.directory), "cat-file", "--batch"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=ENV,
            )
        BATCHES[self] = self._batch
        BATCHES.move_to_end(self)
        oid = self.object(path)
        self._batch.stdin.write(oid.encode() + b"\n")
        self._batch.stdin.flush()
        actual, kind, size = self._batch.stdout.readline().decode().split()
        if actual != oid or kind != "blob":
            raise ValueError(f"{self.pin}:{path}: unexpected {kind} {actual}")
        source = self._batch.stdout.read(int(size))
        if self._batch.stdout.read(1) != b"\n":
            raise ValueError(f"{self.pin}:{path}: truncated Git blob")
        return source

    def close(self):
        if self._batch is not None:
            BATCHES.pop(self)
            self._batch.stdin.close()
            self._batch.stdout.close()
            self._batch.wait()
            self._batch = None


def submodules(cache, pins):
    result = {}
    for pin in sorted(pins):
        tree = Tree(cache, pin)
        for path, (mode, oid) in tree.entries.items():
            if mode != "160000" or path not in tree.links:
                continue
            child = remote_pin(pin, tree.links[path], oid)
            if child:
                result[child] = (pin, path)
        tree.close()
    return result
