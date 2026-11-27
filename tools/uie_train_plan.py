"""Print a training command against a user-provided PaddleNLP v2.8.1 checkout.

This planner never downloads data, runs training, or claims a measured score.
"""
import argparse
import json
from pathlib import Path
import shlex
import sys


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--paddlenlp-checkout",type=Path,required=True)
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--base-model",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--python",default="python")
    p.add_argument("--device",choices=["cpu","gpu"],default="cpu")
    a=p.parse_args()
    script=a.paddlenlp_checkout/"applications/information_extraction/text/finetune.py"
    if not script.is_file():p.error("Expected a PaddleNLP v2.8.1 checkout containing finetune.py")
    if not a.base_model.is_dir():p.error("Supply a local pretrained UIE model directory")
    if a.output.exists():p.error("Choose a fresh output directory; existing checkpoints are preserved")
    for name in ("train.txt","dev.txt","test.txt","manifest.json"):
        if not (a.data/name).is_file():p.error("Missing split file: "+name)
    manifest=json.loads((a.data/"manifest.json").read_text())
    splits=manifest["splits"]
    if any(not splits[s]["prompt_examples"] for s in ("train","dev","test")):
        p.error("All three splits need labeled prompt examples")
    hashes=[set(splits[s]["document_hashes"]) for s in ("train","dev","test")]
    if hashes[0]&hashes[1] or hashes[0]&hashes[2] or hashes[1]&hashes[2]:p.error("Document leakage across splits")
    command=[a.python,str(script.resolve()),"--device",a.device,"--seed","42","--model_name_or_path",str(a.base_model.resolve()),"--output_dir",str(a.output.resolve()),"--train_path",str((a.data/"train.txt").resolve()),"--dev_path",str((a.data/"dev.txt").resolve()),"--max_seq_length","512","--per_device_train_batch_size","4","--per_device_eval_batch_size","4","--num_train_epochs","10","--learning_rate","1e-5","--do_train","--do_eval","--metric_for_best_model","eval_f1","--load_best_model_at_end","True","--evaluation_strategy","steps","--save_strategy","steps","--eval_steps","100","--save_steps","100"]
    print(shlex.join(command))
    print("Do not tune against test.txt. Evaluate entities and relations separately on held-out documents after model selection.",file=sys.stderr)


if __name__=="__main__":main()
