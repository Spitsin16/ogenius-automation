UPDATE scenarios
SET opening_image_url = regexp_replace(
    opening_image_url,
    '^https://[a-z0-9-]+[.]trycloudflare[.]com/assets/([0-9a-f]{32}[.](jpg|png|webp))$',
    'https://vokiri.ru/automation/assets/\1'
)
WHERE opening_image_url ~ '^https://[a-z0-9-]+[.]trycloudflare[.]com/assets/[0-9a-f]{32}[.](jpg|png|webp)$';
