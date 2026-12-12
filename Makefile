# Incremental local build of the website (also used by `docker compose up`). Requirements: see README.md.
#
#   make preview   content (if the year folders changed) → site + search (if anything changed) → serve
#   make content   only tools/build_site.py: year folders → site/content, site/data
#   make site      only the Hugo build into site/public (+ search index)
#   make serve     live-reloading Hugo server (no search)
#   make rebuild   forget what was built and run `make preview` from scratch
#
# Changes are detected by fingerprints (paths, sizes and modification times) stored in .cache/stamps.

HUGO     ?= hugo
PAGEFIND ?= pagefind
PORT     ?= 8080
BASEURL  ?= http://localhost:$(PORT)/
STAMPS   := .cache/stamps
SHELL    := /bin/bash
.SHELLFLAGS := -o pipefail -c

# fingerprint of all regular files under the given paths
FP = find $(1) -type f ! -path '*/__pycache__/*' ! -path 'site/public/*' ! -path 'site/resources/*' \
       ! -name '.hugo_build.lock' -printf '%p %T@ %s\n' 2>/dev/null | sort | md5sum | cut -c1-32
# inputs of tools/build_site.py
CONTENT_SRC := $(wildcard 20[0-9][0-9]_[0-9][0-9]) files results tools README.md

.PHONY: preview content site serve rebuild clean FORCE

preview: $(STAMPS)/site
	@echo "== serving http://localhost:$(PORT)/  (Ctrl+C to stop)"
	python3 -m http.server --directory site/public --bind 0.0.0.0 $(PORT)

content: $(STAMPS)/content
site: $(STAMPS)/site

$(STAMPS)/content.fp: FORCE
	@mkdir -p $(STAMPS)
	@fp="$$($(call FP,$(CONTENT_SRC)))"; echo "$$fp" | cmp -s - $@ || echo "$$fp" > $@

$(STAMPS)/content: $(STAMPS)/content.fp
	@echo "== year folders → site/content"
	python3 tools/build_site.py
	@touch $@

# site/content is excluded: it is rebuilt whenever its inputs change (stamp above)
$(STAMPS)/site.fp: $(STAMPS)/content FORCE
	@fp="$$($(call FP,site/layouts site/assets site/static site/pages site/hugo.toml problems solutions results files)) $$(cat $(STAMPS)/content.fp) $(BASEURL)"; \
	  echo "$$fp" | cmp -s - $@ || echo "$$fp" > $@

$(STAMPS)/site: $(STAMPS)/site.fp
	@echo "== hugo"
	rm -rf site/public
	$(HUGO) --source site --minify --baseURL "$(BASEURL)"
	@echo "== search index"
	$(PAGEFIND) --site site/public
	@touch $@

serve: $(STAMPS)/content
	$(HUGO) server --source site --bind 0.0.0.0 --port 1313 --baseURL http://localhost:1313/ --poll 700ms

rebuild:
	rm -rf $(STAMPS)
	$(MAKE) preview

clean:
	rm -rf site/public site/resources site/content site/data .cache
