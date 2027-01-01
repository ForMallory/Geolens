"""Optional cloud-network settings for actual browser tests (no app changes).
Ordinary local browser tests do not use these options. No TLS bypass.
"""
import os
from urllib.parse import urlparse, unquote

def browser_options():
    options={"executable_path":os.environ.get("CHROMIUM") or None,"args":["--no-sandbox","--disable-dev-shm-usage","--use-angle=swiftshader","--enable-unsafe-swiftshader"]}
    if os.getenv("GEOLENS_TEST_USE_ENV_PROXY")=="1":
        source=os.getenv("HTTPS_PROXY") or os.getenv("HTTP_PROXY")
        if source:
            url=urlparse(source)
            proxy={"server":f"{url.scheme}://{url.hostname}:{url.port}","bypass":"localhost,127.0.0.1"}
            if url.username:proxy["username"]=unquote(url.username)
            if url.password:proxy["password"]=unquote(url.password)
            options["proxy"]=proxy
    if os.getenv("GEOLENS_TEST_BROWSER_HOME"):
        options["env"]={**os.environ,"HOME":os.environ["GEOLENS_TEST_BROWSER_HOME"]}
    return options
