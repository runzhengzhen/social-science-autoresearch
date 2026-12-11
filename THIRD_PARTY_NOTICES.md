# Licenses and dependencies

The author's original material in this distribution uses the personal noncommercial license in LICENSE. Prior grants are not revoked. Bundled third-party source keeps its original notices; see [NOTICE](NOTICE) and [LICENSES](LICENSES).

Flask, pypdf, OpenAI and Anthropic SDKs, Pydantic, termcolor, python-docx and optional PyMuPDF are installed separately. Consult each dependency's license before redistribution. PyMuPDF offers AGPL and commercial licensing options.

Local source archives that lack a confirmed redistribution license are excluded from this repository. A project being available online, copied locally, or used non-commercially does not by itself establish permission to relicense it.

## Policy graph integration

The `policygraph` package adapts the locally authored PolicyGraphRAG workbench integration: corpus adapters, evidence validation, graph construction, retrieval, analysis and optional model connectors. Private asset discovery and archived research datasets are excluded. Optional igraph, SentenceTransformers and Neo4j dependencies are installed separately under their own licenses.

## Topic evaluation integration

`ssresearch.topic_metrics` adapts selected diagnostics from the locally authored topic research pipeline into a dependency-free module. Domain-specific dictionaries, model results and research interpretations are excluded.

## Coding curation

The coding curation workflow is adapted from the local GTFlow normalization and Gioia-editing workflows. GTFlow-derived behavior retains the MIT attribution in NOTICE and LICENSES/GTFlow-MIT.txt. The public integration uses dependency-free records, explicit reviewed decisions, source hashes, preserved evidence and independent output directories; no private coding results or domain-specific merge dictionary are bundled.

## Topic comparison and graph extensions

Topic matching and distribution comparison adapt the local topic-research utilities. The Hungarian assignment implementation and validation are included in the integration code. Graph relation import, SVG figures and GraphML/GEXF export adapt the separately prepared local PolicyGraphRAG public modules. Neither addition bundles model weights, corpora or private results.

## Source manifests and Word footnotes

The source-manifest and native-footnote modules generalize locally maintained provenance-ledger and document-delivery workflows. They use Python standard-library implementations and explicit input schemas. Project-specific paths, manuscript text, bibliographic records and prior document outputs are excluded.
