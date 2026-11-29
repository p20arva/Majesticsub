# Majesticsub development rules

- Respect the requested release scope. Keep unrelated roadmap work out of the change.
- Clearly label planned functionality and disable its controls until they work.
- Preserve existing working behavior. Prefer small, reviewable changes and test business logic independently of the UI.
- Keep documentation synchronized with implementation. Use semantic versioning, update the changelog, and keep the runtime version in `src/majesticsub/__init__.py`.
- Preserve original user files, including screenshots and media. Handle project write failures without losing the previous saved project.
- Keep dependencies focused on the release. Document licensing and packaging implications before incorporating new dependencies.
- Protect secrets and local user data. Obtain explicit authorization before uploading screenshots or media. Download fonts only from approved sources with verified rights and preserve each font's license.
- Document architectural decisions and obtain owner approval for roadmap amendments. Report known limitations, remaining risks, and the checks actually run.
- Obtain owner approval before choosing a project license. Release and tag only after the owner completes local acceptance.
