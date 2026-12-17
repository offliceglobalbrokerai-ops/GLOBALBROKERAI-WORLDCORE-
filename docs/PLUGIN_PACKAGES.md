# WORLDCORE Plugin Packages

## Package format

A plugin package is a ZIP archive with a root-level `plugin.json`. The manifest
contains `plugin_id`, strict `version` (major.minor.patch), optional
`description`, a list of declared `permissions`, optional exact-version
`dependencies`, and an optional safe relative `entrypoint`.

## Local commands

```bash
worldcore-plugins --root ~/.worldcore/plugins list
worldcore-plugins --root ~/.worldcore/plugins install ./my-plugin.zip --sha256 <digest>
worldcore-plugins --root ~/.worldcore/plugins health my-plugin
worldcore-plugins --root ~/.worldcore/plugins uninstall my-plugin
```

## Safety boundaries

- Packages are installed locally; no registry or network download is performed.
- ZIP paths, symlinks, duplicate names, file count and expanded size are checked.
- An optional SHA-256 value detects package tampering; it is not a publisher signature.
- Dependencies must already be installed at the exact requested version (or `*`).
- Package contents are data only. The installer does not import or execute plugin code.
- Permissions are declared in metadata and are not automatically granted.
- The manager is not a sandbox. Do not install untrusted packages or expose its
  unauthenticated API to an untrusted network.

A later milestone must add signed publisher identities, isolated execution,
transactional dependency upgrades and persistent integration with the live
kernel registry before arbitrary plugins can be run.
