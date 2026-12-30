# static-assets

A public repo holding signed json files for approved static assets supported
by scomm.ai: the on-device speech recognition (Moonshine) and Semantic Search
(MiniLM) models, and the voices of Drive Mode.

The app reads two URLs, hardcoded in it:

```
https://github.com/scomm-public/static-assets/releases/latest/download/manifest.json
https://github.com/scomm-public/static-assets/releases/latest/download/drive-voices.json
```

`manifest.json` lists the models. `drive-voices.json` lists the voices, on
their own because released apps refuse a manifest that names a file they do
not know. Both are signed with the same key, `models-k1`.

The app verifies the manifest's Ed25519 signature against the `models-k1` public
key it also carries (`keys/models-k1.public.pem` here). Each file then has
exactly **one** download link, a Hugging Face URL pinned to a commit; there
are no mirrors and no fallbacks. After downloading, the app checks the
file's size and SHA-256 and the file entry's own signature against the bytes
it actually received, and only then swaps it in for the previous file.

No Scomm server is involved: the manifest is on GitHub, the files on Hugging
Face. This repo re-hosts only the few voice files described below.

## Files

| Path | What it is |
|------|------------|
| `sources.json` | The models (`models`) and the voice files (`driveVoices`), each with its one Hugging Face URL, **pinned to a commit**. No hashes; CI computes them. |
| `keys/models-k1.public.pem` | Public key the app trusts. CI refuses to publish a manifest that does not verify with it. |
| `scripts/build_lexicon.py` | Builds the lexicon. The same pinned sources give the same bytes. |
| `scripts/manifest.py` | `build` (download and hash), `sign` and `check`. Python 3 + OpenSSL 3, no packages. |
| `.github/workflows/publish.yml` | On a change to `sources.json` (or by hand): build, sign, publish a release holding both lists, then check them. |
| `.github/workflows/check.yml` | Weekly: checks the signatures and that every URL still serves the signed bytes. |

## Changing a model

1. Find the Hugging Face commit: `https://huggingface.co/api/models/<owner>/<repo>` → `sha`.
2. Edit `sources.json` with a URL like
   `https://huggingface.co/<owner>/<repo>/resolve/<commit>/<path>`. CI refuses
   `resolve/main`, which changes whenever the model owner pushes.
3. Push to `main`. **Publish signed lists** downloads each file, records
   its size and SHA-256 (checked against Hugging Face's own hash), signs, and
   publishes release `manifest-<date>.<run>` as latest.

File names must be ones the app accepts: `encoder_model.onnx`,
`decoder_model.onnx`, `tokenizer.json`, `all-MiniLM-L6-v2.onnx`.

A voice file goes under `driveVoices` instead. Its `name` is its path in the
app's voices folder and must be one the app asks for
(`DriveSherpaTtsModel.fileNames`). Its url may also be on GitHub, in a named
release. A file no such url serves is attached to our own release instead:

- `"build": "lexicon"`: `lexicon-en-us.txt`, the pronunciations Kokoro, Kitten
  and Matcha need. `scripts/build_lexicon.py` makes it from Misaki
  (Apache-2.0) and CMUdict (BSD style). It uses no espeak-ng and nothing from
  the sherpa-onnx file of the same name, whose origin is unclear.
- `"archive"` and `"sha256"`: a file inside a `.tar.bz2`, such as Kokoro
  (Apache-2.0).

The Apache licence is in `licenses/`; CMUdict's is at the top of the lexicon.

## Signing

Secret `MODELS_K1` holds the `models-k1` Ed25519 private key, either as a PEM
(`-----BEGIN PRIVATE KEY-----`) or as JSON
`{"keyId": "models-k1", "privateKey": "<PEM>"}`. Never commit it.

Two kinds of signature, both Ed25519 over UTF-8 with `\0` separators and no
trailing newline:

| Signature | Field | Payload |
|-----------|-------|---------|
| Manifest | top-level `signature` | `scomm-static-assets-v1 \0 <keyId> \0 <sha256 of canonical manifest>` |
| Each file | `models[].signature`, `files[].signature` in the voice list | `scomm-static-asset-file-v1 \0 <keyId> \0 <filename> \0 <sha256> \0 <bytes>` |

`drive-voices.json` holds `signatureKeyId` and `files` (`name`, `url`,
`sha256`, `bytes`, `signature`). Nothing signs the list as a whole; `<filename>`
in a voice file's payload is its `name`.

The canonical manifest is compact JSON with sorted keys, models sorted by
`id`, containing only `formatVersion`, `manifestVersion`, `updated_at` and,
per model, `bytes`, `filename`, `id`, `kind`, `sha256`, `url`. It must match
the app's `ModelSignature.canonicalUnsignedManifestJson`.
