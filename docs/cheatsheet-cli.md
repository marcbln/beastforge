# beastforge CLI cheat sheet

## Most useful

| Task | Command |
|------|---------|
| List creatures | `beastforge list` |
| List as JSON | `beastforge list --json` |
| Inspect parameters | `beastforge params {{name}}` |
| List part presets | `beastforge parts` |
| Generate a package | `beastforge render {{name}}` |
| Generate with an override | `beastforge render {{name}} --set {{key}}={{value}}` |
| Validate everything | `beastforge validate` |
| Validate one recipe | `beastforge validate {{name}}` |
| Compare showroom frames | `beastforge showroom` |
| Accept new references | `beastforge showroom --accept` |
| Contact sheet of the cast | `beastforge showroom --sheet docs/roster.png` |
| Browse the library | `beastforge view` |
| Design a fighter | `beastforge character create {{name}} --base {{base}}` |
| Open the character editor | `beastforge character studio` |
| Export the static site | `beastforge view --export {{dir}}` |
| Print version | `beastforge version` |

## list

> Scan the in-repo library and print the catalog without generating anything.
> More information: `beastforge list --help`

| Task | Command |
|------|---------|
| List all creatures | `beastforge list` |
| Machine-readable catalog | `beastforge list --json` |
| Filter by category | `beastforge list --category {{category}}` |
| List props | `beastforge list --category prop` |
| Filter by tag | `beastforge list --tag {{tag}}` |
| Combine tags (AND) | `beastforge list --tag {{tag}} --tag {{tag2}}` |
| Use another library | `beastforge list --library {{path}}` |

## params

> Show one recipe's declared parameters, defaults, units, and limits.
> More information: `beastforge params --help`

| Task | Command |
|------|---------|
| Show parameters | `beastforge params {{name}}` |
| Machine-readable knobs | `beastforge params {{name}} --json` |
| Inspect an explicit file | `beastforge params {{path}}` |

## parts

> List immutable part presets and their declared parameters, controls, and
> automatic behaviours. Read-only; never generates geometry.
> More information: `beastforge parts --help`

| Task | Command |
|------|---------|
| List every preset version | `beastforge parts` |
| Machine-readable list | `beastforge parts --json` |
| List one preset's versions | `beastforge parts {{name}}` |
| Pin one exact version | `beastforge parts {{name}} --version {{version}}` |
| Filter by family | `beastforge parts --family {{organic\|mechanical\|vehicle}}` |

## render

> Generate one `.glb` plus its sidecar manifest, gated before commit.
> More information: `beastforge render --help`

| Task | Command |
|------|---------|
| Generate a library creature | `beastforge render {{name}}` |
| Generate the crate prop | `beastforge render wooden-crate` |
| Choose the output directory | `beastforge render {{name}} -o {{dir}}` |
| Override a parameter | `beastforge render {{name}} --set {{key}}={{value}}` |
| Overwrite existing outputs | `beastforge render {{name}} --force` |
| Preview without writing | `beastforge render {{name}} --dry-run` |
| Machine-readable report | `beastforge render {{name}} --json` |
| Render an explicit recipe | `beastforge render {{path}}` |

## validate

> Run the single gate; exits non-zero on any error-severity finding.
> More information: `beastforge validate --help`

| Task | Command |
|------|---------|
| Validate the shipped library | `beastforge validate` |
| Validate one creature | `beastforge validate {{name}}` |
| Validate an explicit recipe | `beastforge validate {{path}}` |
| Machine-readable findings | `beastforge validate --json` |

## showroom

> Render turntable and extreme-bend frames and compare them to approved references.
> More information: `beastforge showroom --help`

| Task | Command |
|------|---------|
| Compare the whole library | `beastforge showroom` |
| Compare one creature | `beastforge showroom {{name}}` |
| Accept new references explicitly | `beastforge showroom --accept
beastforge showroom --sheet docs/roster.png   # labelled contact sheet` |
| Machine-readable report | `beastforge showroom --json` |

## view

> Serve the library locally or write a self-contained static bundle.
> More information: `beastforge view --help`

| Task | Command |
|------|---------|
| Browse the library | `beastforge view` |
| Serve without opening a browser | `beastforge view --no-browser` |
| Serve on a fixed port | `beastforge view --port {{port}}` |
| Use a custom cache | `beastforge view --cache-dir {{dir}}` |
| Export the static site | `beastforge view --export {{dir}}` |
| Replace an earlier export | `beastforge view --export {{dir}} --force` |
| Preview an export | `beastforge view --export {{dir}} --dry-run` |

## character

> Design humanoid fighters with semantic sliders, then compile or render them.
> More information: `beastforge character --help`

| Task | Command |
|------|---------|
| List base fighters | `beastforge character bases` |
| Inspect the slider catalog | `beastforge character schema --json` |
| Create a character | `beastforge character create {{name}} --base {{base}}` |
| Update a character | `beastforge character update {{name}} --set {{slider}}={{value}}` |
| Compile to a recipe | `beastforge character compile {{name}}` |
| Render a preview | `beastforge character preview {{name}} -o {{dir}}` |
| Open the editor | `beastforge character studio` |
| List saved characters | `beastforge character list --json` |

### bases

> List the authored fighter recipes a character can derive from.
> More information: `beastforge character bases --help`

| Task | Command |
|------|---------|
| List base fighters | `beastforge character bases` |
| Machine-readable list | `beastforge character bases --json` |

### schema

> Print the closed slider catalog, enum options, palette roles, and bases.
> More information: `beastforge character schema --help`

| Task | Command |
|------|---------|
| Print the catalog | `beastforge character schema` |
| Inspect one base's palette | `beastforge character schema --base {{base}}` |
| Machine-readable catalog | `beastforge character schema --json` |

### create

> Create a character document and compile its recipe.
> More information: `beastforge character create --help`

| Task | Command |
|------|---------|
| Create from a base | `beastforge character create {{name}} --base {{base}}` |
| Set a slider | `beastforge character create {{name}} --base {{base}} --set height=1.05` |
| Recolour a palette role | `beastforge character create {{name}} --base {{base}} --palette skin=#8d5a3b` |
| Choose a hair style | `beastforge character create {{name}} --base {{base}} --option hair_style=long` |
| Add a description | `beastforge character create {{name}} --base {{base}} --description "Lean southpaw"` |
| Overwrite an existing character | `beastforge character create {{name}} --base {{base}} --force` |
| Compile without writing | `beastforge character create {{name}} --base {{base}} --dry-run` |

### update

> Patch an existing character and recompile it.
> More information: `beastforge character update --help`

| Task | Command |
|------|---------|
| Change a slider | `beastforge character update {{name}} --set belly=1.15` |
| Change a colour | `beastforge character update {{name}} --palette cloth=#2f3b46` |
| Change the hair style | `beastforge character update {{name}} --option hair_style=topknot` |
| Preview the patch | `beastforge character update {{name}} --set build=1.1 --dry-run` |

### compile

> Write the full beastforge recipe for a character.
> More information: `beastforge character compile --help`

| Task | Command |
|------|---------|
| Compile in place | `beastforge character compile {{name}}` |
| Compile to a path | `beastforge character compile {{name}} -o {{path}}` |
| Print the plan only | `beastforge character compile {{name}} --dry-run` |

### preview

> Compile and render a GLB plus manifest, reusing the studio cache.
> More information: `beastforge character preview --help`

| Task | Command |
|------|---------|
| Render a preview | `beastforge character preview {{name}}` |
| Copy the package to a directory | `beastforge character preview {{name}} -o {{dir}}` |
| Machine-readable stats | `beastforge character preview {{name}} --json` |

### export

> Render a character into a distribution directory.
> More information: `beastforge character export --help`

| Task | Command |
|------|---------|
| Export a package | `beastforge character export {{name}} -o {{dir}}` |
| Overwrite an existing package | `beastforge character export {{name}} -o {{dir}} --force` |

### list

> List saved character documents.
> More information: `beastforge character list --help`

| Task | Command |
|------|---------|
| List characters | `beastforge character list` |
| Machine-readable list | `beastforge character list --json` |

### get

> Print one character document and its effective values.
> More information: `beastforge character get --help`

| Task | Command |
|------|---------|
| Show a character | `beastforge character get {{name}}` |
| Machine-readable document | `beastforge character get {{name}} --json` |

### delete

> Delete a character document and its compiled recipe.
> More information: `beastforge character delete --help`

| Task | Command |
|------|---------|
| Delete with confirmation | `beastforge character delete {{name}}` |
| Delete without a prompt | `beastforge character delete {{name}} --force` |
| Preview the deletion | `beastforge character delete {{name}} --dry-run` |

### studio

> Open the loopback visual editor and its JSON API.
> More information: `beastforge character studio --help`

| Task | Command |
|------|---------|
| Open the studio | `beastforge character studio` |
| Serve without a browser | `beastforge character studio --no-browser` |
| Serve on a fixed port | `beastforge character studio --port {{port}}` |
| Use a custom cache | `beastforge character studio --cache-dir {{dir}}` |

## objects

```bash
# List every object version (versioned and legacy)
beastforge objects list
beastforge objects list --category prop --json
beastforge objects list --tag crate --tag wood

# Show the interface, sockets, sub-objects, instances and motion
beastforge objects show cart
beastforge objects show wheel@1.0.0 --json

# Build a deterministic package tree and archive
beastforge objects package wooden-crate@1.1.0 -o dist/packages
beastforge objects package cart@1.0.0 --dry-run --json

# Draft an object block for a legacy recipe
beastforge objects adopt riot-rod --dry-run
beastforge objects adopt riot-rod

# Retire an unreferenced version
beastforge objects withdraw wheel@0.9.0 --dry-run
```

## catalog

```bash
# Rebuild and commit library/catalog.json (and write packages)
beastforge catalog build

# Compare in memory, write nothing, exit 3 on drift
beastforge catalog build --check

# CI gate: rebuild every entry and report fingerprint drift
beastforge catalog verify
beastforge catalog verify wooden-crate@1.1.0 --json
```

## beastforge-mcp

> Run the MCP stdio server for the character studio.
> More information: `beastforge-mcp --help`

| Task | Command |
|------|---------|
| Print the version | `beastforge-mcp --version` |
| Run the stdio server | `beastforge-mcp` |
| Use another library | `beastforge-mcp --library {{path}}` |

## version

> Print `beastforge <semver>` and exit 0.
> More information: `beastforge version --help`

| Task | Command |
|------|---------|
| Print the version | `beastforge version` |
| Root version flag | `beastforge --version` |

## about

> Print name, version, purpose, maintainer, license, repository, and docs.
> More information: `beastforge about --help`

| Task | Command |
|------|---------|
| Show the about screen | `beastforge about` |
