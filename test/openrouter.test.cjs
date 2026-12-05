const assert = require('node:assert/strict');
const {describe, it} = require('node:test');
const {scoreWithOpenRouter} = require('../dist/main/openrouter.js');

const summary = {
  current_role: 'Health AI lead',
  earlier_roles: ['Research engineer'],
  skills: ['clinical models'],
  education: [],
  evidence: ['Built diagnosis models'],
};
const judgment = {alignment: 5, evidence: 3, ability: 2, because: 'The summary lists a role related to the search term.'};

function completion(content) {
  return new Response(JSON.stringify({
    choices: [{finish_reason: 'stop', message: {role: 'assistant', content: JSON.stringify(content)}}],
  }), {status: 200, headers: {'Content-Type': 'application/json'}});
}

describe('OpenRouter scoring', () => {
  it('sends two JSON calls per person and sorts by the local score', async () => {
    const bodies = [];
    const fetchImpl = async (input, init) => {
      const body = JSON.parse(init.body);
      bodies.push({url: String(input), body, authorization: init.headers.Authorization, redirect: init.redirect});
      const system = body.messages.find(message => message.role === 'system').content;
      return completion(system.startsWith('Summarize') ? summary : judgment);
    };
    const previous = {model: process.env.OR_MODEL, key: process.env.OR_API_KEY};
    process.env.OR_MODEL = 'fixture-model';
    process.env.OR_API_KEY = 'synthetic-customer';
    try {
      const result = await scoreWithOpenRouter({
        search_term: 'ai for healthcare',
        prospects: [
          {id: 2, company: 'Other Clinic', position: 'Nurse'},
          {id: 1, company: 'Mayo Clinic', position: 'Health AI Lead'},
        ],
      }, fetchImpl);
      assert.deepEqual(result.scores.map(item => item.id), [1, 2]);
      assert.equal(result.scores[0].score, 76);
    } finally {
      for (const [name, value] of [['OR_MODEL', previous.model], ['OR_API_KEY', previous.key]]) {
        if (value === undefined) delete process.env[name];
        else process.env[name] = value;
      }
    }
    assert.equal(bodies.length, 4);
    assert.equal(bodies[0].url, 'https://openrouter.ai/api/v1/chat/completions');
    assert.equal(bodies[0].redirect, 'error');
    assert.equal(bodies[0].body.model, 'fixture-model');
    assert.equal(bodies[0].body.temperature, 0);
    assert.equal(bodies[0].body.max_completion_tokens, 1600);
    assert.deepEqual(bodies[0].body.response_format, {type: 'json_object'});
    assert.deepEqual(bodies[0].body.provider, {allow_fallbacks: false, require_parameters: true});
    assert.equal(bodies[0].authorization, 'Bearer synthetic-customer');
    assert.equal(JSON.stringify(bodies[0].body).includes('Mayo'), false);
    assert.equal(bodies[2].body.messages.at(-1).content.includes('Mayo Clinic'), true);
    assert.equal(bodies[0].body.messages.some(message => message.content?.includes?.('search term')), false);
  });
});
