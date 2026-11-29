"""One image, several Condense applications: OHMEN_ROLE picks which one runs."""
import sys

from . import kafka_io as kio

ROLES = ("pulse", "core", "baseline", "dash")


def main():
    role = (sys.argv[1] if len(sys.argv) > 1 else kio.env("OHMEN_ROLE", default="core")).lower()
    if role not in ROLES:
        sys.exit(f"OHMEN_ROLE must be one of {ROLES}")
    kio.ensure_topics()
    mod = __import__(f"ohmen.{role}", fromlist=["run"])
    mod.run()


if __name__ == "__main__":
    main()
