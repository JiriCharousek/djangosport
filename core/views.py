from django.http import HttpResponse


ROBOTS_TXT = """User-agent: *
Allow: /$
Allow: /kaminka/$
Disallow: /kaminka/detail/
Disallow: /kaminka/historie/
Disallow: /kaminka/historie-nova/
Disallow: /kaminka/login/
Disallow: /kaminka/password_reset/
Disallow: /kaminka/statistika-provozu/
Disallow: /admin/
Disallow: /accounts/
Crawl-delay: 10

User-agent: GPTBot
Disallow: /

User-agent: ChatGPT-User
Disallow: /

User-agent: OAI-SearchBot
Disallow: /

User-agent: ClaudeBot
Disallow: /

User-agent: CCBot
Disallow: /

User-agent: Bytespider
Disallow: /

User-agent: Amazonbot
Disallow: /

User-agent: Meta-ExternalAgent
Disallow: /

User-agent: AhrefsBot
Disallow: /

User-agent: SemrushBot
Disallow: /

User-agent: MJ12bot
Disallow: /

User-agent: DotBot
Disallow: /

User-agent: PetalBot
Disallow: /
"""


def robots_txt(request):
    response = HttpResponse(ROBOTS_TXT, content_type="text/plain; charset=utf-8")
    response["Cache-Control"] = "public, max-age=86400"
    return response
