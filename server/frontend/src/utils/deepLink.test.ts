import { describe, expect, it } from 'vitest'

import { parseDeepLink } from './deepLink'

describe('parseDeepLink', () => {
  it('maps file aliases to the Drive file page', () => {
    expect(parseDeepLink('hackabi://file/abc123')).toEqual({ path: '/drive/f/abc123' })
    expect(parseDeepLink('hackabi://doc/abc123')).toEqual({ path: '/drive/f/abc123' })
    expect(parseDeepLink('hackabi://sheet/abc123')).toEqual({ path: '/drive/f/abc123' })
    expect(parseDeepLink('hackabi://present/abc123')).toEqual({ path: '/drive/f/abc123' })
  })

  it('escapes the file id instead of trusting it', () => {
    expect(parseDeepLink('hackabi://file/a%2Fb%20c')).toEqual({ path: '/drive/f/a%2Fb%20c' })
  })

  it('falls back to Drive when a file link carries no id', () => {
    expect(parseDeepLink('hackabi://file/')).toEqual({ path: '/drive' })
    expect(parseDeepLink('hackabi://file')).toEqual({ path: '/drive' })
  })

  it('accepts a site path in the authority or the path', () => {
    expect(parseDeepLink('hackabi://drive/f/abc123')).toEqual({ path: '/drive/f/abc123' })
    expect(parseDeepLink('hackabi://sheets/abc123')).toEqual({ path: '/sheets/abc123' })
    expect(parseDeepLink('hackabi:///writer/docx/abc123')).toEqual({
      path: '/writer/docx/abc123',
    })
    expect(parseDeepLink('hackabi:///f/signup')).toEqual({ path: '/f/signup' })
  })

  it('keeps the query so a slide or search link still lands where it should', () => {
    expect(parseDeepLink('hackabi://slides/presentation/p1?slide=3')).toEqual({
      path: '/slides/presentation/p1?slide=3',
    })
  })

  it('accepts verified links on the tenant hosts only', () => {
    expect(parseDeepLink('https://office.hackabi.com/suite')).toEqual({ path: '/suite' })
    expect(parseDeepLink('https://desk.hackabi.com/suite')).toEqual({ path: '/suite' })
    expect(parseDeepLink('https://desk.hackabi.com/drive/f/abc?s=1')).toEqual({
      path: '/drive/f/abc?s=1',
    })
    expect(parseDeepLink('https://evil.example/drive/f/abc')).toBeNull()
  })

  it('rejects what is not ours', () => {
    expect(parseDeepLink(null)).toBeNull()
    expect(parseDeepLink('')).toBeNull()
    expect(parseDeepLink('not a url')).toBeNull()
    expect(parseDeepLink('hackabi://unknown/abc')).toBeNull()
    expect(parseDeepLink('hackabi:///settings')).toBeNull()
    expect(parseDeepLink('mailto:someone@example.com')).toBeNull()
    expect(parseDeepLink('https://office.hackabi.com/../etc')).toBeNull()
  })

  it('never produces a protocol-relative path', () => {
    expect(parseDeepLink('hackabi:///')).toBeNull()
    expect(parseDeepLink('https://office.hackabi.com//evil.example')).toBeNull()
  })
})
