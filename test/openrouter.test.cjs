const assert = require('node:assert/strict');
const {describe, it} = require('node:test');
const {scoreWithOpenRouter} = require('../dist/main/openrouter.js');

const analysis = {
  current_role: 'Health software buyer',
  earlier_roles: ['Clinic operations'],
  skills: ['vendor selection'],
  education: [],
  evidence: ['Buys clinical software'],
};
const judgment = {score: 82, reason: 'The analysis shows a current buyer of clinical software.'};

function completion(content) {
  return new Response(JSON.stringify({
    choices: [{finish_reason: 'stop', message: {role: 'assistant', content: JSON.stringify(content)}}],
  }), {status: 200, headers: {'Content-Type': 'application/json'}});
}

describe('OpenRouter scoring', () => {
  it('sends two JSON calls per lead and keeps the model score', async () => {
    const bodies = [];
    const fetchImpl = async (input, init) => {
      const body = JSON.parse(init.body);
      bodies.push({url: String(input), body, authorization: init.headers.Authorization, redirect: init.redirect});
      const system = body.messages.find(message => message.role === 'system').content;
      return completion(system.startsWith('Analyze') ? analysis : judgment);
    };
    const previous = {model: process.env.OR_MODEL, key: process.env.OR_API_KEY};
    process.env.OR_MODEL = 'fixture-model';
    process.env.OR_API_KEY = 'synthetic-key';
    try {
      const result = await scoreWithOpenRouter({
        rubric: 'Prefer people who buy healthcare software.',
        prospects: [
          {id: 2, company: 'Harbor Robotics', position: 'Field technician'},
          {id: 1, company: 'Northwind Clinics', position: 'Health software buyer'},
        ],
      }, fetchImpl);
      assert.deepEqual(result.scores.map(item => item.id), [1, 2]);
      assert.equal(result.scores[0].score, 82);
    } finally {
      if (previous.model === undefined) delete process.env.OR_MODEL;
      else process.env.OR_MODEL = previous.model;
      if (previous.key === undefined) delete process.env.OR_API_KEY;
      else process.env.OR_API_KEY = previous.key;
    }
    assert.equal(bodies.length, 4);
    assert.equal(bodies[0].url, 'https://openrouter.ai/api/v1/chat/completions');
    assert.equal(bodies[0].redirect, 'error');
    assert.equal(bodies.every(call => call.body.model === 'fixture-model'), true);
    assert.equal(bodies[0].body.temperature, 0);
    assert.equal(bodies[0].body.max_completion_tokens, 1600);
    assert.deepEqual(bodies[0].body.response_format, {type: 'json_object'});
    assert.deepEqual(bodies[0].body.provider, {allow_fallbacks: false, require_parameters: true});
    assert.equal(bodies[0].authorization, 'Bearer synthetic-key');
    assert.equal(bodies.every(call => call.url === 'https://openrouter.ai/api/v1/chat/completions'), true);
    assert.equal(JSON.stringify(bodies[0].body).includes('Northwind'), false);
    assert.equal(bodies[2].body.messages.at(-1).content.includes('Northwind Clinics'), true);
    assert.equal(bodies[1].body.messages.at(-1).content.includes('Prefer people who buy healthcare software.'), true);
    assert.equal(bodies[0].body.messages.some(message => message.content?.includes?.('rubric')), false);
  });
});
