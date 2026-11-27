"""Authenticated Flask inference API. Does not expose arbitrary paths or shell tools."""
from __future__ import annotations

import hmac
import os

from .safety import ResearchError


def create_app(engine=None, *, token=None):
    from flask import Flask, jsonify, request
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=256_000, PROPAGATE_EXCEPTIONS=False)
    token = token or os.environ.get("SSRESEARCH_SERVICE_TOKEN")
    if not token or len(token)<24:
        raise ResearchError("Set a service token of at least 24 characters before starting the API")

    @app.get("/health")
    def health():
        return jsonify(status="ready" if engine is not None else "model_not_configured", version="0.1.0")

    @app.post("/v1/extract")
    def extract():
        supplied = request.headers.get("Authorization", "")
        if not hmac.compare_digest(supplied,"Bearer "+token):
            return jsonify(error="unauthorized"),401
        if not request.is_json:
            return jsonify(error="JSON body required"),415
        body = request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)-{"text","document_id"} or not isinstance(body.get("text"),str) or not 1<=len(body["text"])<=50_000 or not isinstance(body.get("document_id","document"),str) or len(body.get("document_id","document"))>64:
            return jsonify(error="Invalid extraction request; supply text and optional document_id"),400
        if engine is None:
            return jsonify(error="Local UIE model not configured; no prediction was made"),503
        try:
            from .extraction import flatten_uie
            prediction = engine.extract(body["text"])
            flattened = flatten_uie(prediction,body.get("document_id","document"))
            return jsonify(backend=engine.backend, result=flattened, metrics=None, notice="Metrics require a separately labeled held-out test set")
        except Exception:
            # Deliberately omit payload and exception details from logs/responses.
            return jsonify(error="Inference failed; input was not logged"),503

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify(error="Request exceeds size limit"),413

    return app
