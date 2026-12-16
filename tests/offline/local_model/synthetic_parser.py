import csv
from itertools import groupby
from pathlib import Path


def parse(input_path, input_type):
    reply_role = {'raw': 'seller', 'agent': 'assistant'}[input_type]
    reply_key = {'raw': 'seller_turn_after', 'agent': 'agent_turn_after'}[input_type]
    path = Path(input_path)
    candidates = []
    with path.open(newline='') as stream:
        for dialog_id, rows in groupby(csv.DictReader(stream), lambda row: row['dialog']):
            turns = [{'role': row['role'], 'content': row['content']} for row in rows]
            for i, turn in enumerate(turns):
                if turn['role'] != 'user':
                    continue
                following = next((t['content'] for t in turns[i+1:i+2] if t['role'] == reply_role), None)
                candidates.append({
                    'candidate_id': f'synth-pizzeria-{dialog_id}-{i + 1}',
                    'dialog': turns[:i+1],
                    'source_meta': {'file': path.name, 'dialog': dialog_id},
                    reply_key: following,
                })
    return candidates
