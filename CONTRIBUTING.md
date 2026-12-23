# Contributing

Bug reports, wrongly blocked sites and pull requests are welcome.

- **A site is wrongly blocked or missed:** run `./networkguard.sh check <site>` and include the output. The lists come from other projects, so the lasting fix is usually a report to [HaGeZi](https://github.com/hagezi/dns-blocklists) or [OISD](https://oisd.nl).
- **Never post** your query log, `policy/home.toml` or anything from `data/`. They show what people in your home visit.
- **Security problems:** use "Report a vulnerability" under the repository's Security tab, not a public issue.

## Code

```bash
python3 -m pip install -e "controller[dev]"
```

```bash
cd controller && python3 -m pytest -q
```

Add a test with each change. The [implementation plan](docs/IMPLEMENTATION-PLAN.md) lists open work. By contributing, you agree to license your work under [Apache-2.0](LICENSE).
