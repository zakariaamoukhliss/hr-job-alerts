# robots.txt lines relied on (fetched 2026-11-02 with UA hr-job-alerts-spike/0.1)

## apis.indeed.com
User-agent: *
Disallow: /
## www.linkedin.com (generic group)
User-agent: *
Disallow: /

# Notice: If you would like to crawl LinkedIn,
# please email whitelist-crawl@linkedin.com to apply
# for white listing.
(also: Disallow: /jobs-guest/ in the named groups)

## www.rekrute.com (names Claude agents)
User-agent: Claude-SearchBot
Allow: /
Disallow: /fr/offres.html
Disallow: /offres.html

User-agent: Claude-User
Allow: /
Disallow: /fr/offres.html
Disallow: /offres.html

User-agent: ClaudeBot
Allow: /
Disallow: /fr/offres.html
Disallow: /offres.html

