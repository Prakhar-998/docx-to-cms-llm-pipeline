// node --test tests/userscript.test.js : the userscript's input contract matches what docx2cms writes
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { validate, slug } = require('../userscript/cms-bulk-import.user.js');

test('accepts the example output', () => {
  const data = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'examples', 'sample_output.json'), 'utf8'));
  assert.strictEqual(validate(data), data);
});

test('rejects a wrong shape with a precise message', () => {
  assert.throws(() => validate({}), /JSON array/);
  assert.throws(() => validate([{ section: 'A' }]), /section 0/);
  assert.throws(() => validate([{ section: 'A', articles: [{ title: 'Q' }] }]), /article 0: "hash_path"/);
});

test('slug matches the Python slugify for plain titles', () => {
  assert.strictEqual(slug('What is RAG?'), 'what-is-rag');
  assert.strictEqual(slug('  SQL vs NoSQL: Which One?  '), 'sql-vs-nosql-which-one');
});
