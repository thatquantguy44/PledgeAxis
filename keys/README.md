# Trusted release keys

This directory contains public minisign keys only. The initial state has no
active key because the release operator's authorized signing identity has not
been supplied to this checkout.

To activate signing, an authorized operator creates the key outside this
repository, commits only `<key-id>.pub`, then adds a matching `active` entry
with its public key text and SHA-256 fingerprint to `trusted-keys.json`.
Never commit, paste, or log a private key.
