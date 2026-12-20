import re
import time
from collections import OrderedDict


class AnswerCache:
    """Small in-memory cache for repeated standalone questions. The key includes the index version, so a re-crawl clears it."""

    def __init__(self, size=500, ttl=3600):
        self.size, self.ttl, self._d = size, ttl, OrderedDict()

    @staticmethod
    def key(text, version):
        return f"{version}|" + re.sub(r"\W+", " ", text.lower()).strip()

    def get(self, key):
        hit = self._d.get(key)
        if not hit or time.time() - hit[0] > self.ttl:
            return None
        self._d.move_to_end(key)
        return hit[1]

    def put(self, key, value):
        self._d[key] = (time.time(), value)
        self._d.move_to_end(key)
        while len(self._d) > self.size:
            self._d.popitem(last=False)
