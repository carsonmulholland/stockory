#!/bin/bash
# Netlify runs this before publishing. Exit 0 = skip, exit 1 = publish.
last="$CACHED_COMMIT_REF"; now="$COMMIT_REF"
# Nothing to compare with, or someone asked for this publish by hand: publish.
[ -z "$last" ] || [ -z "$now" ] || [ "$last" = "$now" ] && exit 1
git cat-file -e "$last^{commit}" 2>/dev/null || git fetch -q --depth=1 origin "$last" 2>/dev/null
git cat-file -e "$last^{commit}" 2>/dev/null || exit 1
git diff --quiet "$last" "$now" -- . ':(exclude)prices.json' && exit 0
exit 1
