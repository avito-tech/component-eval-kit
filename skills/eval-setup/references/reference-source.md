## Step 2. Inspect a reference project

### 2.1. Git source

Read the selected Git tree using the repository's supported access method.
For example, with a local mirror in `SOURCE_REPO` and a resolved `SHA`,
extract the eval directory into a private temporary directory.

```bash
REF_DIR="$(mktemp -d)"
git -C "$SOURCE_REPO" archive --output="$REF_DIR/offline.tar" "$SHA" tests/offline/ &&
  tar -xf "$REF_DIR/offline.tar" -C "$REF_DIR"
```

For a remote repository, use an authorized checkout or archive of the same
revision. If it is unavailable, use a matching local checkout supplied by
the user. Report a missing source or invalid ref instead of substituting
another revision. Inspect the reference before running any code.

### 2.2. Local source

For `--source=path:<dir>`, read `<dir>/tests/offline/` in place. Copy only
the reviewed files in step 4.

### 2.3. Build the file list

Trace each CLI's imports down to the leaf modules, including imports inside
functions and modules loaded only when generating reports. Compare the
requirements with the target's framework, dependencies, and minimum Python
version. Classify each file.

- **Copy** shared tools and self-contained tests for schemas, selection,
  bootstrap calculations, artifacts, and diagnostics.
- **Adapt** reusable code that embeds a project integration. Preserve CLI
  interfaces and shared logic. Remove reference-specific gateway calls,
  path tables, and assumptions about context and model settings. The target
  adapter owns its client and input preparation. Use local fixtures or a
  temporary Git repository for generic tests.
- **Skip** integrations and tests that require components, SDKs, services,
  or production data unavailable in the target. Document the reason.
  Fix a failing generic test or its dependencies before finishing.

Show the list and the reasons for adaptations and omissions on `init`.
On `sync` or `check`, account for prior decisions in `.scaffold-source`,
new dependencies, and target registrations. Inspect differences in adapted
files before transferring updates. For `check`, proceed directly to the
read-only comparison in step 4.
