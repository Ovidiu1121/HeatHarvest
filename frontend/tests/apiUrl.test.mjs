import assert from 'node:assert/strict'
import test from 'node:test'
import { LOCAL_API_URL, resolveApiUrl } from '../src/apiUrl.ts'

test('uses the local backend when no address is set', () => {
    assert.equal(LOCAL_API_URL, 'http://127.0.0.1:8000')
    assert.equal(resolveApiUrl(undefined), LOCAL_API_URL)
    assert.equal(resolveApiUrl('   '), LOCAL_API_URL)
})

test('uses the hosted backend address without a trailing slash', () => {
    assert.equal(resolveApiUrl(' https://heatharvest-api.onrender.com/ '), 'https://heatharvest-api.onrender.com')
})
