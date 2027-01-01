#!/usr/bin/env python3
"""Synthetic freeze and owner-gate controls without a product invocation."""

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import run_held_out_1 as held


class FreezeControls(unittest.TestCase):
    def setUp(self):
        scratch = held.ROOT / '.tmp'
        scratch.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix='held-out-1-controls-', dir=scratch)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.known = self.root / 'known'
        self.known.mkdir()
        self.synthetic = self.root / 'synthetic'
        self.synthetic.mkdir()
        known_model = dict(type='Project', description='first description', elements=[{'id': 'seen-marker'}])
        known_data = dict(schemaVersion='ontograph.gufo.ontouml-examples.instances.v1',
                          individuals=[{'id': 'seen-marker'}], links=[], attributeValues=[])
        self.profile = {'cases': [dict(caseRef='seen-control',
                                      model=self.bind(self.known, 'model.json', known_model),
                                      instances=self.bind(self.known, 'data.json', known_data))]}
        shape = dict(conforms=True, results=[])
        query = dict(name='synthetic-select', text='SELECT ?term WHERE { VALUES ?term { <https://example.invalid/> } }',
                     variables=['term'], rows=[['<https://example.invalid/>']])
        self.expected = dict(status='projected', ruleIds=[], shacl=shape,
                             pellet=dict(consistent=True, unsatisfiable=[]), entailments=[], queries=[query])
        self.freeze = dict(schemaVersion='ontograph.held-out-1.freeze.v1',
                           profileSha256=held.PROFILE_DIGEST,
                           cases=[self.case('synthetic-control')])
        self.comment_id = '1234567'
        self.comment_url = f'{held.ISSUE}#issuecomment-{self.comment_id}'
        self.digest = 'sha256:' + 'd' * 64
        self.comment = dict(id=int(self.comment_id), node_id='synthetic-identifier',
                            issue_url='https://api.github.com/repos/governance-foundation/ontograph/issues/3813',
                            html_url=self.comment_url,
                            created_at='2026-12-13T15:00:00Z', updated_at='2026-12-13T15:00:00Z',
                            user=dict(login=held.OWNER_ACCOUNT[0], id=held.OWNER_ACCOUNT[1]),
                            body=f'HELD-OUT-1 freeze {self.digest}')

    def bind(self, directory, name, obj):
        data = json.dumps(obj).encode('utf-8')
        (directory / name).write_bytes(data)
        return dict(path=name, sha256=held.sha(data))

    def case(self, ref):
        model = dict(type='Project', elements=[{'id': ref}])
        data = dict(schemaVersion='ontograph.gufo.ontouml-examples.instances.v1',
                    individuals=[{'id': ref}], links=[], attributeValues=[])
        return dict(caseRef=ref, model=self.bind(self.synthetic, f'{ref}-model.json', model),
                    instances=self.bind(self.synthetic, f'{ref}-data.json', data),
                    expectations=self.bind(self.synthetic, f'{ref}-expected.json', self.expected))

    def check_freeze(self):
        return held.validate_freeze(self.freeze, self.synthetic, self.profile, self.known)

    def test_complete_synthetic_manifest_validates_without_subprocess(self):
        with patch.object(held.subprocess, 'check_output') as launched, patch.object(held.subprocess, 'run') as run:
            self.assertEqual(len(self.check_freeze()), 1)
            launched.assert_not_called()
            run.assert_not_called()

    def test_missing_and_invalid_owner_reference(self):
        for invalid in (None, '', held.ISSUE, self.comment_url.replace('/3813#', '/3912#')):
            with self.assertRaisesRegex(ValueError, 'owner comment URL'):
                held.owner_comment_id(invalid)
        self.assertEqual(held.owner_comment_id(self.comment_url), self.comment_id)

    def test_wrong_account_issue_digest_and_multiple_markers_fail(self):
        self.assertEqual(held.verify_owner(self.comment, self.comment_id, self.digest)['id'], int(self.comment_id))
        mutations = [dict(user=dict(login='someone-else', id=1)), dict(issue_url=self.comment['issue_url'][:-1]),
                     dict(body='HELD-OUT-1 freeze sha256:' + 'a' * 64),
                     dict(body=self.comment['body'] + '\nHELD-OUT-1 freeze sha256:' + 'a' * 64)]
        for mutation in mutations:
            with self.assertRaisesRegex(ValueError, 'does not bind'):
                held.verify_owner({**self.comment, **mutation}, self.comment_id, self.digest)

    def test_incomplete_freeze_cannot_reach_a_subprocess(self):
        self.freeze['cases'][0].pop('expectations')
        (self.synthetic / 'freeze.json').write_text(json.dumps(self.freeze), encoding='utf-8')
        args = ['run_held_out_1.py', '--owner-record', self.comment_url]
        args.extend(('--freeze', str(self.synthetic / 'freeze.json')))
        args.extend(('--source-commit', 'a' * 40, '--binary-sha256', 'sha256:' + 'b' * 64,
                     '--archive-sha256', 'sha256:' + 'c' * 64))
        for key in ('binary', 'archive', 'output', 'gufo', 'java', 'tools', 'owlready-java', 'jena-home', 'jena-java'):
            args.extend(('--' + key, str(self.root / key)))
        with (patch.object(sys, 'argv', args), patch.object(held.subprocess, 'check_output') as launched,
              patch.object(held.subprocess, 'run') as run):
            with self.assertRaisesRegex(ValueError, 'missing or unexpected fields'):
                held.main()
            launched.assert_not_called()
            run.assert_not_called()

    def test_reused_known_ref_model_and_instance_payload_are_refused(self):
        case = self.freeze['cases'][0]
        original = copy.deepcopy(case)
        case['caseRef'] = 'seen-control'
        with self.assertRaisesRegex(ValueError, 'known NINE-1 case ref'):
            self.check_freeze()
        case.update(original)
        known_model = dict(type='Project', description='replacement text', elements=[{'id': 'seen-marker'}])
        case['model'] = self.bind(self.synthetic, 'modified-known-model.json', known_model)
        with self.assertRaisesRegex(ValueError, 'reused NINE-1 model'):
            self.check_freeze()
        case.update(original)
        known_bytes = (self.known / 'data.json').read_bytes()
        (self.synthetic / 'known-instance-copy.json').write_bytes(known_bytes)
        case['instances'] = dict(path='known-instance-copy.json', sha256=held.sha(known_bytes))
        with self.assertRaisesRegex(ValueError, 'reused NINE-1 instances'):
            self.check_freeze()

    def test_duplicate_case_path_and_payload_fail(self):
        case = self.freeze['cases'][0]
        self.freeze['cases'].append(copy.deepcopy(case))
        with self.assertRaisesRegex(ValueError, 'duplicate or known'):
            self.check_freeze()
        second = self.case('second-control')
        self.freeze['cases'][1] = {**second, 'model': case['model']}
        with self.assertRaisesRegex(ValueError, 'duplicate bound file path'):
            self.check_freeze()
        model = json.loads((self.synthetic / case['model']['path']).read_bytes())
        self.freeze['cases'][1]['model'] = self.bind(self.synthetic, 'separate-model.json', model)
        with self.assertRaisesRegex(ValueError, 'duplicate model payload'):
            self.check_freeze()

    def test_digest_path_and_duplicate_json_key_fail(self):
        case = self.freeze['cases'][0]
        original = case['model']
        case['model'] = {**original, 'sha256': 'sha256:' + '0' * 64}
        with self.assertRaisesRegex(ValueError, 'digest|SHA-256 mismatch'):
            self.check_freeze()
        case['model'] = {**original, 'path': '../known/model.json'}
        with self.assertRaisesRegex(ValueError, 'outside freeze'):
            self.check_freeze()
        with self.assertRaisesRegex(ValueError, 'duplicate JSON key'):
            held.parse(b'{"cases": [], "cases": []}')

    def test_nonlocal_and_non_select_queries_fail_before_execution(self):
        cases = self.check_freeze()
        query = cases[0][2]['queries'][0]
        for text in (
            'SELECT ?x FROM <https://example.invalid/> WHERE { ?x ?p ?o }',
            'SELECT ?x WHERE { OPTIONAL { SERVICE <https://example.invalid/> { ?x ?p ?o } } }',
            'ASK { ?x ?p ?o }',
        ):
            query['text'] = text
            with self.assertRaisesRegex(ValueError, 'external graphs|only SPARQL SELECT'):
                held.prepare_queries(cases)
        query['text'] = self.expected['queries'][0]['text']
        self.assertIn(('synthetic-control', 'synthetic-select'), held.prepare_queries(cases))


if __name__ == '__main__':
    unittest.main(verbosity=2)
