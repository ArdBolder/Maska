"""Проверка покрытия по координатам. Особые случаи для просмотра вручную."""
from pathlib import Path
from collections import Counter
import csv
import json
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from engine import LABELS, TOKENS

docs = {d['id']:d for d in map(json.loads,(root/'benchmark/test12.jsonl').read_text('utf8').splitlines())}

def rows(name):
    with (root/'results/test12'/name).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream, delimiter=';'))

def span(row):
    return int(row['start']), int(row['end']), row['label']

def plain(text):
    return text.replace('\n',' ↵ ')

def inside(t, a, b, preds):
    out = []
    last = a
    for i,j,label in preds:
        if a < j and i < b:
            out.append(t[last:max(last,i)])
            out.append('['+TOKENS[label]+']')
            last = min(j,b)
    return plain(''.join(out) + t[last:b])

data = rows('spans.csv')
totals = rows('summary.csv')
for mode in ['D','R']:
    previous = {}
    for version in ['1.1','1.2']:
        selected = [r for r in data if r['version']==version and r['mode']==mode]
        group = Counter()
        details,extra,overshoot = [],[],[]
        for key,d in docs.items():
            t = d['text']
            per = [r for r in selected if r['id']==key]
            preds = sorted(span(r) for r in per if r['match']!='fn')
            gold = sorted(span(x) for x in d['spans'])
            assert sorted(span(r) for r in per if r['match']!='fp') == gold
            intervals = set(i for a,b,_ in preds for i in range(a,b))
            incomplete = False
            for a,b,k in gold:
                mask = [i in intervals for i in range(a,b)]
                status = 'full' if all(mask) else ('partial' if any(mask) else 'open')
                row = next(r for r in per if span(r)==(a,b,k))
                assert row['coverage'] == status
                group[status] += 1
                group['tp' if (a,b,k) in preds else 'fn'] += 1
                if version=='1.1':
                    previous[key,a,b,k] = inside(t,a,b,preds)
                if status=='full':
                    continue
                incomplete = True
                group['characters'] += sum(t[i].isalnum() and i not in intervals for i in range(a,b))
                hint = 'есть' if row['warning']=='True' else 'нет'
                details.append('\n'.join([
                    f"{key}    {LABELS[k]}    " + ('Открыто полностью' if status=='open' else 'Частичная замена'),
                    'Сообщение    ' + plain(t),
                    'По разметке    ' + plain(t[a:b]),
                    'Версия 1.1    ' + previous[key,a,b,k],
                    'Версия 1.2    ' + inside(t,a,b,preds),
                    'Подсказка на оставшейся части    ' + hint]))
            group['incomplete_docs'] += incomplete
            group['clean_fp'] += int(not gold and bool(preds))
            for a,b,k in preds:
                if (a,b,k) in gold:
                    continue
                group['fp'] += 1
                item = f"{key}    {LABELS[k]}    «{plain(t[a:b])}»\n" + plain(t)
                if any(i < b and a < j for i,j,_ in gold):
                    if all(i in intervals for p,q,_ in gold if p<b and a<q for i in range(p,q)):
                        overshoot.append(item)
                    continue
                extra.append(item)
        summary = next(x for x in totals if x["version"]==version and x["mode"]==mode)
        for k in ['tp','fn','fp','partial','full','open','incomplete_docs']:
            assert group[k] == int(summary[k])
        print(mode,version,group,'outside',len(extra))
        if version!='1.2' or mode!='D':
            continue
        content = ['МАСКА 1.2   /   Ошибки на новых сообщениях',
            'Режим «Правила + Natasha». Все данные вымышлены. Номер N соответствует записи в benchmark/test12.jsonl. Символ ↵ обозначает перенос строки. Метки показаны без номера и только в пределах анализируемого фрагмента. Подсказка означает, что подсветка затронула хотя бы один оставшийся символ.',
            f"1. Не полностью скрытые фрагменты   /   {len(details)}",
            *details,
            f"2. Данные скрыты полностью, но захвачены лишние слова   /   {len(overshoot)}",
            *overshoot,
            f"3. Замены вне размеченных фрагментов   /   {len(extra)}",
            *extra]
        assert (len(details),len(overshoot),len(extra))==(25,2,13)
        (root/'Ошибки на новой выборке.txt').write_text('\n\n'.join(content)+'\n',encoding='utf-8-sig')
