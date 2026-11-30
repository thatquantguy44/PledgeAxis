# PledgeAxis local release workflow

## Boundary

Only an authorized PledgeAxis release operator may set
`PLEDGEAXIS_SOURCE_ROOT`. The path is a local build input; no PledgeAxis source
path is included in a bundle, service image, response, log, or browser.
GitHub Actions is not required for promotion or verification.

The operator must provide:

1. A clean, non-symlinked PledgeAxis checkout at the intended full commit.
2. An active public key registered in `keys/trusted-keys.json`.
3. The matching private minisign key outside every repository.
4. A local `minisign` executable compatible with the pinned release
   toolchain.
5. An empty output directory.

## Promote and verify

```bash
export PLEDGEAXIS_SOURCE_ROOT=/absolute/path/to/PledgeAxis
python scripts/release.py promote \
  --source-root "$PLEDGEAXIS_SOURCE_ROOT" \
  --bundle-dir /private/release-output \
  --key-id <active-key-id> \
  --secret-key /private/keys/<active-key-id>.key

python scripts/release.py verify --bundle-dir /private/release-output
```

Promotion checks root identity and cleanliness, archives the resolved commit,
builds the wheel and vectors from that archive, writes a canonical manifest,
signs it with minisign, and writes a non-trust promotion record outside the
bundle. QuantMeridian receives only the sealed bundle.

The initial repository state has no active signing key. `PA_KEY_UNTRUSTED` is
therefore the expected fail-closed result until an authorized operator registers
the public key. Do not add a placeholder or test key to production trust.

## Stable release errors

| Code | Meaning |
| --- | --- |
| `PA_ROOT_UNSET` | Source root was omitted. |
| `PA_ROOT_UNREADABLE` | Source root cannot be read. |
| `PA_ROOT_NOT_REPOSITORY` | Source root is not the PledgeAxis Git top level. |
| `PA_ROOT_DIRTY` | Tracked or untracked source changes exist. |
| `PA_ROOT_SYMLINK` | Root or imported model path is symbolic. |
| `PA_REVISION_MISMATCH` | Requested revision is not the resolved source commit. |
| `PA_SOURCE_TOCTOU` | The source tree changed while promotion was constructed. |
| `PA_BUNDLE_NOT_EMPTY` | Bundle output already contains a file. |
| `PA_KEY_UNTRUSTED` | Key ID is absent, inactive, retired, or revoked. |
| `PA_MINISIGN_UNAVAILABLE` | The pinned signing tool is not locally available. |
| `PA_SIGNATURE_FAILED` | minisign could not create or verify the signature. |
| `PA_ARTIFACT_DIGEST_MISMATCH` | A sealed bundle artifact does not match its manifest. |

## Key lifecycle and rollback

Add a new active key before retiring the prior key. A revoked key may not sign a
new release. Historical rollback is a redeploy of the previously recorded
QuantMeridian image digest and its complete embedded bundle; copying only a
wheel, signature, or binding is invalid.
