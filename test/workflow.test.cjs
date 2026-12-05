const assert = require('node:assert/strict');
const {describe, it} = require('node:test');
const {analyze, cleanSearchTerm} = require('../dist/main/workflow.js');

const summary = {
  current_role: 'Health AI lead',
  earlier_roles: ['Research engineer'],
  skills: ['clinical models'],
  education: [],
  evidence: ['Built diagnosis models'],
};

describe('cleanSearchTerm', () => {
  it('keeps a short search term', () => {
    assert.equal(cleanSearchTerm('  ai for healthcare  '), 'ai for healthcare');
  });

  it('rejects links and contact details', () => {
    assert.throws(() => cleanSearchTerm('See example.invalid/path'), /Invalid search term/);
    assert.throws(() => cleanSearchTerm('user@example.invalid'), /Invalid search term/);
  });
});

describe('analyze', () => {
  it('summarizes company and title, then scores that summary', async () => {
    const calls = [];
    const result = await analyze({name: 'Ada Example', company: 'Mayo Clinic', role: 'Health AI Lead'}, 'ai for healthcare', async (system, input) => {
      calls.push({system, input});
      if (calls.length === 1) return summary;
      return {alignment: 5, evidence: 3, ability: 2, because: 'The summary lists a role related to the search term.'};
    });
    assert.equal(calls.length, 2);
    assert.deepEqual(calls[0].input, {company: 'Mayo Clinic', position: 'Health AI Lead'});
    assert.equal(JSON.stringify(calls[0].input).includes('Ada'), false);
    assert.equal(calls[0].system.includes('search term'), false);
    assert.deepEqual(calls[1].input, {search_term: 'ai for healthcare', summary});
    assert.equal(result.score, 76);
    assert.equal(result.reason, 'The summary lists a role related to the search term.');
  });

  it('does not ask for a score when the summary is unusable', async () => {
    let calls = 0;
    await assert.rejects(() => analyze(
      {name: '', company: 'Mayo Clinic', role: 'Health AI Lead'},
      'ai for healthcare',
      async () => { calls += 1; return {summary: 'too loose'}; },
    ), /Invalid model summary/);
    assert.equal(calls, 1);
  });

  it('rejects a model-written total and a non-integer mark', async () => {
    await assert.rejects(() => analyze(
      {name: '', company: 'Mayo Clinic', role: 'Health AI Lead'},
      'ai for healthcare',
      async (_system, input) => 'summary' in input
        ? {alignment: true, evidence: 3, ability: 2, because: 'Cited.', score: 100}
        : summary,
    ), /Invalid model score/);
  });
});
