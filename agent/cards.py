"""Product cards for the chat UI.

Cards are rebuilt from the database for the product ids the orchestrator validated, so the price, stock,
image and link a customer sees can never come from model-generated text.
"""
from helsin.persian import format_money
from products.selectors import products_for_ids


def build_cards(product_ids):
    cards = []
    for p in products_for_ids(list(product_ids)):
        cards.append({
            'id': p.pk,
            'name': p.name,
            'brand': p.brand.name if p.brand_id else '',
            'category': p.category.name,
            'price': int(p.price),
            'price_display': format_money(p.price),
            'old_price_display': format_money(p.old_price) if p.old_price else '',
            'in_stock': p.stock > 0,
            'url': p.get_absolute_url(),
            'image_url': p.image_src,
            'image_alt': p.image_description,
        })
    return cards
