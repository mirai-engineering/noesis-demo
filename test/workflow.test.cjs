const assert = require('node:assert/strict');
const {describe, it} = require('node:test');
const {analyze, cleanRubric} = require('../dist/main/workflow.js');

const analysis = {
  current_role: 'Health software buyer',
  earlier_roles: ['Clinic operations'],
  skills: ['vendor selection'],
  education: [],
  evidence: ['Buys clinical software'],
};
const rubric = 'Prefer people who buy healthcare software.';

describe('cleanRubric', () => {
  it('keeps a short rubric', () => {
    assert.equal(cleanRubric('  prefer buyers  '), 'prefer buyers');
  });

  it('rejects links and contact details', () => {
    assert.throws(() => cleanRubric('See example.invalid/path'), /Invalid rubric/);
    assert.throws(() => cleanRubric('user@example.invalid'), /Invalid rubric/);
  });
});

describe('analyze', () => {
  it('analyzes company and title, then evaluates that analysis against the rubric', async () => {
    const calls = [];
    const result = await analyze({name: 'Mina Okada', company: 'Northwind Clinics', role: 'Health software buyer'}, rubric, async (system, input) => {
      calls.push({system, input});
      if (calls.length === 1) return analysis;
      return {score: 82, reason: 'The analysis shows a current buyer of clinical software.'};
    });
    assert.equal(calls.length, 2);
    assert.deepEqual(calls[0].input, {company: 'Northwind Clinics', position: 'Health software buyer'});
    assert.equal(JSON.stringify(calls[0].input).includes('Mina'), false);
    assert.equal(calls[0].system.includes('rubric'), false);
    assert.deepEqual(calls[1].input, {rubric, analysis});
    assert.equal(result.score, 82);
    assert.equal(result.reason, 'The analysis shows a current buyer of clinical software.');
  });

  it('does not ask for a score when the analysis is unusable', async () => {
    let calls = 0;
    await assert.rejects(() => analyze(
      {name: '', company: 'Northwind Clinics', role: 'Health software buyer'},
      rubric,
      async () => { calls += 1; return {summary: 'too loose'}; },
    ), /Invalid model summary/);
    assert.equal(calls, 1);
  });

  it('rejects a non-integer score and extra fields', async () => {
    await assert.rejects(() => analyze(
      {name: '', company: 'Northwind Clinics', role: 'Health software buyer'},
      rubric,
      async (_system, input) => 'analysis' in input
        ? {score: 82.5, reason: 'Cited.', alignment: 5}
        : analysis,
    ), /Invalid model score/);
  });
});
