"""Initial worker limits for the 2 GiB lab host. Tune from measurements."""
import ipaddress
import os


bind = "0.0.0.0:5000"
workers = 2
worker_class = "gthread"
threads = 2
timeout = 40
secure_scheme_headers = {"X-FORWARDED-PROTO": "https"}
# Only the declared proxy may assert HTTPS. Flask does not interpret raw forwarded headers.
forwarded_allow_ips = str(ipaddress.IPv4Address(os.environ.get("DAWAK_PROXY_IP", "127.0.0.1")))
forwarder_headers = ""
