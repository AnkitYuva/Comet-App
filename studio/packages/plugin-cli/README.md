# @comet/plugin-cli

Checks and packs [Comet](https://github.com/AnkitYuva/Comett) plugins
with the app's own code, so a package that passes here is one the app will add.

```sh
npm install --save-dev @comet/plugin-cli
npx comet-plugin check
npx comet-plugin pack
```

- `check [folder]` checks what npm would publish from the folder: the
  manifest, its files, the npm name and version, and the panels' use of the
  page components.
- `pack [folder]` runs `npm pack`, checks the archive as adding it would, and
  keeps the `.tgz` only when it has no errors. `--pack-destination <folder>`
  chooses where it goes.

The manifest's JSON Schema ships as `@comet/plugin-cli/plugin.schema.json`.
`comet-plugin --version` prints the plugin API it checks for, which is also
the package's version.

Start a plugin with `npm create comet-plugin`.
