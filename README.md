# dedupe-scan

Group duplicate files by size and content hash, then print the bytes you could reclaim. Only files whose size already collides get hashed, so big trees stay cheap.

```sh
python -m dedupe ~/Downloads --min-bytes 4096
```

Sample tail of a run:

```
4 duplicate groups, 128.4 MiB reclaimable
```

`--json` switches to machine output. `--db scan.sqlite3` keeps each scan in sqlite so later runs can be compared. Exit code 2 means bad arguments or a missing directory.
