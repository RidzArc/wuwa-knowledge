.PHONY: install validate format manifest rag bundle test all
install:
	pip install -r requirements.txt
validate:
	python tools/validate.py --strict
format:
	python tools/format_json.py
manifest:
	python tools/build_manifest.py
rag:
	python tools/build_rag_chunks.py
test:
	pytest -q
bundle: manifest rag
	tar -czf dist/wuwa-knowledge-bundle.tar.gz data knowledge schemas sources collectors/registry.json knowledge.config.json manifest.json -C dist rag
all: format validate manifest test
