"""Lavoratori finti per i test: devono stare in un modulo importabile dal processo figlio."""

import time


def never_ends(path, output_dir, pipe, options):
    pipe.send(("progress", 1, 10))
    time.sleep(120)


def crashes(path, output_dir, pipe, options):
    raise SystemExit(3)
