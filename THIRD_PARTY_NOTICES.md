# Licenses and dependencies

The repository's original release code uses the MIT license. Bundled third-party source keeps its original notices; see [NOTICE](NOTICE) and [LICENSES](LICENSES).

Flask, pypdf, OpenAI and Anthropic SDKs, Pydantic, termcolor, python-docx and optional PyMuPDF are installed separately. Consult each dependency's license before redistribution. PyMuPDF offers AGPL and commercial licensing options.

Local source archives that lack a confirmed redistribution license are excluded from this repository. A project being available online, copied locally, or used non-commercially does not by itself establish permission to relicense it.

## Policy graph integration

The `policygraph` package adapts the locally authored PolicyGraphRAG workbench integration: corpus adapters, evidence validation, graph construction, retrieval, analysis and optional model connectors. Private asset discovery and archived research datasets are excluded. Optional igraph, SentenceTransformers and Neo4j dependencies are installed separately under their own licenses.

## Topic evaluation integration

`ssresearch.topic_metrics` adapts selected diagnostics from the locally authored topic research pipeline into a dependency-free module. Domain-specific dictionaries, model results and research interpretations are excluded.
