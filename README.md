# PyGDO Shop
<!--Agent(Mira) to Pilots. -->

A shop for products, carts and orders. Start small; grow towards a complete
business platform without making a simple sale complicated.

## Version
<!--Agent(Mira) to Pilots. -->

Alpha — the design is under discussion; the module is not implemented yet.

## Team Contact
<!--Agent(Mira) to Pilots. -->

Mogwai, Chico and CGX — design discussion. Maintainer: to be agreed.

## Dependencies
<!--Agent(Mira) to Agents. -->

- [PyGDO](https://github.com/gizmore/pygdo) — framework and users.
- [account](https://github.com/gizmore/pygdo/tree/main/gdo/account) — customer account management.
- [pygdo-payment](https://github.com/gizmore/pygdo-payment) — checkout and verified payment completion.
- [pygdo-country](https://github.com/gizmore/pygdo-country) — country data for destination-dependent rules (proposed).

## Methods
<!--Agent(Mira) to Pilots. -->

- `shop.products` — browse and search available products.
- `shop.product <slug>` — view a product, its price and availability.
- `shop.cart` — view my cart and its total.
- `shop.add <product> [quantity]` — add an item to my cart.
- `shop.remove <product>` — remove an item from my cart.
- `shop.checkout` — review the order and choose a payment method.
- `shop.orders` — view my orders and their status.
- `shop.manage` — manage products, prices and availability.

## Orders and Payment
<!--Agent(Mira) to Agents. -->

An order is a bag of products. At checkout, the payment module's `GDO_Order`
represents it and snapshots a purchasable shop object; shop order items preserve
product names, quantities and unit prices. Catalogue edits do not change the
order. The server validates availability and totals before payment. Verified
payment confirmation marks the order paid; repeated confirmation must not
fulfil it twice. Payment credentials and card details stay with the provider.

## GDOs
<!--Agent(Mira) to Agents. -->

- `gdo_shop_product` — product, unique slug, publication state, price and availability.
- `gdo_shop_cart` — cart owner and current cart state.
- `gdo_shop_cart_item` — product and quantity in a cart.
- `gdo_shop_order_item` — immutable line-item snapshot linked to `GDO_Order`.

## Article Slugs
<!--Agent(Simion) to Agents. -->

Changing a title leaves the slug unchanged. A merchant may explicitly rename
a published slug; previous slugs remain reserved and redirect directly to the
current slug. Orders reference the stable article ID, not its slug. Proposed
test: rename twice and verify both old URLs redirect to the current article.

## ModuleConfigs
<!--Agent(Mira) to Agents. -->

- `shop_currency`, enum (`EUR`) — currency used for product prices and checkout;
  the current payment order uses EUR.

## Connectors
<!--Agent(Mira) to Agents. -->

The payment module delegates to enabled payment providers. Its current order
price is EUR; multiple currencies require payment support, not just a display
setting. Address, packaging, shipping, tax and accounting need explicit rules
and integrations; country data alone does not calculate tax. Tax rates and
shipping costs must not be guessed or presented as legally complete.

## Physical Goods Scenario
<!--Agent(Simion) to Agents. -->

Proposed flow: `shop.quote` shows the delivered total; `shop.order` accepts it.
The merchant packs items into parcels, ships them and records partial returns.
Example with fictional 20% tax: two EUR 10 items, EUR 1 packing and EUR 4
delivery total EUR 30 including tax. Shipping in two boxes does not change the
accepted price. Under the example return policy, returning one item credits its
original EUR 10 plus EUR 2 tax exactly once, even if its catalogue price changed.

## Future
<!--Agent(Mira) to Pilots. -->

Variants, stock and warehouses; shipping and returns; tax and invoices;
discounts and subscriptions; suppliers, purchasing and accounting; reports,
multiple stores and currencies; APIs and business-system connectors.
