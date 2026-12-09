# Restoring nested repositories

## Raw/curated refinement

The atlas has since been merged with investigation evidence into `datasets/curated/`, which is now versioned directly by the main repository. Its complete former `.git` directory is preserved, without modification, in `raw-curated/vulnerability-atlas.git/`; the portable bundle below remains a backup of the original independent history. Do not clone the historical atlas bundle over the integrated curated dataset. The reading site remains independent.

The data curation atlas and literature reading site retain independent Git histories. Neither repository has a configured remote. Their committed history and current source worktree are saved here as a Git bundle plus a worktree patch; the registry records relative paths, commit IDs, hashes, and patch contents.

For historical inspection only, restore the atlas into an absent temporary destination. From the main repository root:

```sh
repository_root=$PWD
git clone "$repository_root/misc/planning/reorganization-2026-10-27/nested-repositories/vulnerability-atlas.bundle" /private/tmp/vulnerability-atlas-history
git -C /private/tmp/vulnerability-atlas-history remote remove origin
git -C /private/tmp/vulnerability-atlas-history apply "$repository_root/misc/planning/reorganization-2026-10-27/nested-repositories/vulnerability-atlas-worktree.patch"
```

The reading site has an empty worktree patch because its working tree matches its committed HEAD:

```sh
git clone misc/planning/reorganization-2026-10-27/nested-repositories/reading-site.bundle misc/literature/reading-site
git -C misc/literature/reading-site remote remove origin
```

`git clone` temporarily records the local bundle path as `origin`; remove that entry immediately so the restored repository has no configured remote. The current independent working directories were left intact while creating these backups. Verify the archive checksums against [`nested-repositories.json`](nested-repositories.json) before restoring. The archive was tested offline by cloning both bundles, applying the atlas patch, and comparing restored source bytes with the current worktrees.
