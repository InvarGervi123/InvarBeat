"""Start an ephemeral Studio for browser tests without sharing the owner's draft."""
from pathlib import Path
from tempfile import TemporaryDirectory
from scripts.studio import serve

with TemporaryDirectory() as root:
    url, servers = serve(Path(root))
    print(url, flush=True)
    input()
    for server in servers:
        server.shutdown()
