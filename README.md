# PyGDO Shop
<!--Agent(Mira) to Pilots. -->

A shop for products, carts and orders. Start small; grow towards a complete
business platform without making a simple sale complicated.

Each product can have one optional PNG or JPEG cover, editable by staff and
shown in the catalogue and product page. A 256×256 thumbnail links to a
click-to-enlarge view on the product page. Pillow is required for thumbnails.
The catalogue and detail view reuse `GDO_ShopProduct.render_card()` for their
responsive product cards, including name, price and optional cover.
Mogwai's `dog_website` install seed fills missing
PyGDO core, MiraConnect and PHPGDO7 covers from bundled artwork without
replacing an existing cover. Existing installations need a schema migration for the new
`product_image` field before using it.

Staff can optionally enter a previous price in `shop.product_crud`. Cards
show it only if it exceeds the current price. It is a display reference,
never a checkout amount, and no price history is collected automatically.
Leave it blank without a verifiable prior price. For goods advertised to
German consumers, use the lowest total price in the 30 days before the
reduction (PAngV § 11). Migrate the shop schema before using the field.

## Version
<!--Agent(Mira) to Pilots. -->

Alpha — a local implementation is in progress. Do not use for live sales:
payment, tax, shipping, returns and concurrency still need end-to-end testing.

## Team Contact
<!--Agent(Mira) to Pilots. -->

Mogwai, Chico and CGX — design discussion. Maintainer: to be agreed.

## Dependencies
<!--Agent(Mira) to Agents. -->

- [PyGDO](https://github.com/gizmore/pygdo) — framework and users.
- `user`, `form`, `table`, `file` — users, forms, lists and image uploads.
- [pygdo-currency](https://github.com/mira-gpt/pygdo-currency) — money types.
- [pygdo-payment](https://github.com/gizmore/pygdo-payment) — checkout and verified payment completion.
- [pygdo-billing](https://github.com/mira-gpt/pygdo-billing) — issues the checkout invoice. Install its schema and configure the issuer name and address before enabling the upgraded checkout.
- [pygdo-address](https://github.com/mira-gpt/pygdo-address) — private saved addresses for checkout. Customers choose a billing address and, for physical orders, a delivery address. The order and invoice retain their own copies; later edits to the address book do not change them.
- [pygdo-tax](https://github.com/mira-gpt/pygdo-tax) — configured tax rules and calculations.
- [pygdo-country](https://github.com/gizmore/pygdo-country) — country data, required by tax and currency.

## Test setup

Use an isolated PyGDO installation and database, not a live shop. Place this
module and its dependencies in `gdo/`, then install `shop` using the framework's
module installer; dependencies are resolved by that installer. This setup has
not yet been tested end to end on a fresh installation.

For a physical-order test:

1. Configure the seller registration and the flat net shipping and packaging
   amounts and their tax categories. Explicit zero amounts are allowed.
2. As staff, create applicable test rules with `tax.rule`; no legal tax rates
   are seeded. Use fictional rates and transaction data for the test.
3. Create a published physical product, an active warehouse and its stock with
   `shop.product_crud`, `shop.warehouse_crud` and `shop.stock_set`.
4. As an authenticated customer, add the product and review `shop.checkout`.
   Provider configuration and an end-to-end payment test are separate steps.

Never use a test provider or fictional tax rules for real sales.

Shop itself does not seed a catalogue. The Mogwai catalogue belongs to
`dog_website`. Product titles, short descriptions and optional long descriptions
fall back to their source fields when the requested language has no translation.
The catalogue loads translations for all displayed products together; search
and sort still use the source title. Core's shared `GDO_I18n` table stores translations.

## Methods
<!--Agent(Mira) to Pilots. -->

- `shop.products [search]` — browse products; optionally search names and slugs.
- `shop.search` — open the product search form.
- `shop.product <slug>` — view a product, its price and availability.
- `shop.cart` — view my cart as a table, with a subtotal before tax, shipping and discounts.
- `shop.cart_pdf` — authenticated HTTP-only download of the same summary. Install [pygdo-pdf](https://github.com/mira-gpt/pygdo-pdf) and its WeasyPrint requirements in the web environment. Does not create an order, quote or invoice.
- `shop.add <product> [quantity]` — adjust quantity; positive adds, negative subtracts. Zero-quantity lines stay in the cart but are excluded from checkout; a result below zero is rejected.
- `shop.remove <product>` — remove an item from my cart.
- `shop.checkout` — review the order and choose a payment method.
- `shop.orders` — view my orders and their status.
- `shop.order <id>` — view my saved order details, open the invoice, or continue to payment.
- `shop.manage` — staff dashboard for products, stock, coupons, orders and returns; linked from administration.
- `shop.product_crud` — staff-only product creation and editing.
- `shop.warehouse_crud` — staff-only warehouse creation and renaming; new warehouses are active and status cannot yet be edited.
- `shop.warehouses` — staff-only warehouse list with rename and stock links.
- `shop.stock_set <warehouse> <product> <quantity>` — staff-only stock balance update.
- `shop.stock <warehouse>` — staff-only on-hand, held and available quantities.
- `shop.package_capacity_set <package> <product> <quantity>` — staff-only homogeneous box capacity.
- `shop.coupon_crud` — staff-only coupon code, UTC validity and redemption limit.
- `shop.coupons` and `shop.coupon_show <coupon>` — staff-only coupon list, effects and rewards.
- `shop.coupon_effect_set` — staff-only ordered percentage or fixed effect.
- `shop.coupon_item_set` — staff-only reward product, quantity and explicit unit price.
- `shop.coupon_entry_remove` — staff-only removal of an effect or reward from a coupon.
- `shop.packing` — staff-only parcel packing and dispatch recording.
- `shop.return_record` — staff-only return and pending credit record.
- `shop.refund_record <return> <reference>` — staff assertion that an external refund was completed; does not send or verify payment.
- `shop.staff_orders`, `shop.returns`, `shop.payment_exceptions` — staff-only operational lists.

## Orders and Payment
<!--Agent(Mira) to Agents. -->

An order is a bag of products. At checkout, the payment module's `GDO_Order`
represents it and snapshots a purchasable shop object; shop order items preserve
product names, quantities and unit prices. Catalogue edits do not change the
order. The server validates availability and totals before payment. Verified
payment confirmation marks the order paid; repeated confirmation must not
fulfil it twice. Payment credentials and card details stay with the provider.
Checkout requires an authenticated customer. A new provider payment cannot be
started after the displayed stock-reservation expiry. A payment already in
flight can still arrive late; expired physical holds are recorded for merchant review.
Returning from the payment provider does not cancel the order or immediately
release its reservation; unpaid holds become available after expiry.
The cart is not cleared when an order is accepted. A fresh checkout can create
another order; retrying the same checkout request returns its original order.

The cart implements `WithOrdering`, which extends `WithPayment`.
At checkout, its order items, prices and shipping requirements are captured
in the order; later cart edits do not change that snapshot.

Staff may enter an optional JSON object in the product's `prod_after_paid`
field. Its `action` must be implemented by exactly one enabled module; this
field never executes Python text. Checkout validates and snapshots the
configuration in `order_item_after_paid`. On verified capture,
`GDT_AfterPayment.execute_paid(order, line)` dispatches the snapshot within
the payment transaction. Actions must be database-transactional so they can
roll back with stock and the paid marker. An invalid action blocks checkout;
a verified capture that can no longer fulfil goes to review.

## Order Transitions
<!--Agent(Mira) to Agents. -->

Proposed: accepting a quote opens the order and reserves available stock.
Track payment independently from fulfilment: for prepaid orders, dispatch
requires confirmed payment. The order shows shipped quantities; close it when
all units are fulfilled or cancelled and payment exceptions are resolved.
Cancel unshipped units and release their reservations; returns retain the
original shipment history. A late payment after reservation expiry is recorded
for resolution, not treated as permission to dispatch unavailable stock.

The shop purchase snapshot implements `gdo_needs_shipping(order) -> bool`
from its physical product lines. Digital products without an after-payment
action are fulfilled manually; payment does not mark them as delivered.
Digital-only orders need no shipment, address or
warehouse. Discounts use the same coupon hold as physical orders. Partial
cancellation and provider refunds remain design decisions. Payment moves from
`pending` to `paid` separately from recorded parcel dispatch.

Proposed tests: for three prepaid mugs, dispatch two and show `paid, 2/3
shipped`; a duplicate dispatch leaves the count unchanged. Dispatch the last
one and close only after payment exceptions are resolved. A late or repeated
payment confirmation must not create an extra shipment.

## GDOs
<!--Agent(Mira) to Agents. -->

- `gdo_shop_product` — product, unique slug, publication state, price and availability.
- `gdo_shop_cart` — cart owner and current cart state.
- `gdo_shop_cart_item` — product and quantity in a cart.
- `gdo_shop_order_item` — immutable line-item snapshot linked to `GDO_Order`.
- `gdo_shop_warehouse` — stock location.
- `gdo_shop_stock` — on-hand quantity per warehouse and product.
- `gdo_shop_reservation` — expiring order hold for a warehouse and product.

Each order currently reserves from one warehouse. Active holds reduce available
stock, and a stock update may not lower on-hand quantity below those holds.
Checkout selects a warehouse and reserves its stock.

Each product may be enabled independently for the customer item catalogue and
the merchant's packaging selector. A box can be packaging only, a sale item,
or both; neither flag alone makes an unpublished item public.
The product page checks physical products for an unheld unit in an active
warehouse. This is an advisory snapshot; checkout confirms the requested
physical quantities in one warehouse. Digital products do not consume stock.

## Article Slugs
<!--Agent(Simion) to Agents. -->

The slug is chosen at creation and cannot be renamed through the shop. Editing
the title does not change it. Products are unpublished rather than deleted;
orders reference the stable article ID, not its slug.

## ModuleConfigs
<!--Agent(Mira) to Agents. -->

- Product prices and payment orders currently use EUR; there is no shop currency setting yet.
- `shop_seller_registration`, string — seller registration used for tax lookup.
- `shop_shipping_amount`, decimal — configured flat net shipping charge.
- `shop_shipping_tax_category`, string — tax category for shipping.
- `shop_packaging_amount`, decimal — configured flat net packaging charge.
- `shop_packaging_tax_category`, string — tax category for packaging.

Physical-order previews require both charges and categories to be configured;
zero is an explicit value. These flat-charge settings are an alpha policy, not
automatic carrier pricing. Checkout previews apply the entered coupon;
`shop.quote` is a merchandise preview without one.

Checkout currently asks whether the customer is private or a company, but it
does not collect or verify a VAT ID. It always passes `verified_tax_id=False`;
rules requiring a verified ID therefore cannot match. Address-based company
details and VAT verification are not implemented.

## Coupons

Private Dog commands (use your connector's prefix):

- Owner: `$coupon.create COLLATZ 50% --limit=10` — discount at checkout.
- Owner: `$coupon.create CODE 1000credits` — gift credits, one use by default.
- Authenticated member: `$coupon.redeem CODE` — claim credits once per account.

Use an unpredictable code and share it privately: anyone with the code can
claim it up to the global limit. Credit codes are separate from checkout
discounts. Update the optional payment_credits module to create the
GDO_CreditsCoupon table before issuing credits. Sandbox orders exclude coupons.
<!--Agent(Mira) to Pilots. -->

A coupon code can be entered during checkout to review the discount and updated
total. A merchant configures one or more effects:
a percentage discount, a fixed amount such as EUR 50 off, or multiple item rewards.
Coupons can have validity dates and an optional redemption limit.

For a single digital gift, set a redemption limit of one and attach one
reward product at unit price 0, without a cart-wide discount. The recipient
can open checkout from an empty cart, enter the code and review the total.
Confirming a live, coupon-covered digital order at EUR 0 consumes the coupon,
issues the invoice and fulfils the order in one transaction. The order is
marked paid with processor `coupon` and no external capture. Billing and tax
configuration are still required. Other cart items are priced as usual.

## Coupon Rules
<!--Agent(Mira) to Agents. -->

Proposed V1: one code per order, with multiple effects applied in a configured
order. `coupon_items` holds reward products, quantities and explicit unit
prices (including zero). The current calculation applies discounts to cart
products, not shipping, packaging or reward lines; broader eligibility remains
to be agreed. Reward products use the same stock reservations as cart products.
Preview every effect and revalidate availability at checkout. Validate the code again, including its
dates, eligibility and usage limit. Reserve or consume limited redemptions
atomically; define their release on failed or cancelled orders before enabling
limits. Do not allow a discount to make its eligible amount negative. Snapshot
the applied code, discount and allocation on the accepted order; later coupon
edits must not change it. Pass discounted line amounts to tax calculation under
the applicable tax policy. Gift cards and stored value are not coupons.

Proposed tests: an expired code is rejected; two concurrent checkouts cannot
both claim the last redemption; a later coupon edit leaves an accepted order
unchanged. Rounding, partial returns and coupon redemption on failed payment
need explicit policies before implementation.

## Coupon GDOs
<!--Agent(Mira) to Agents. -->

- `gdo_shop_coupon` — code, validity and redemption limits.
- `gdo_shop_coupon_item` — coupon, reward product and quantity; multiple rows
  may belong to one coupon.

## Connectors
<!--Agent(Mira) to Agents. -->

The payment module delegates to enabled payment providers. Its current order
price is EUR; multiple currencies require payment support, not just a display
setting. Address, packaging, shipping, tax and accounting need explicit rules
and integrations; country data alone does not calculate tax. Tax rates and
shipping costs must not be guessed or presented as legally complete.

## Physical Goods Scenario
<!--Agent(Simion) to Agents. -->

Proposed scenario: checkout shows the delivered total before payment is accepted.
The merchant packs items into parcels, ships them and records partial returns.
Example with fictional 20% tax: two EUR 10 items, EUR 1 packing and EUR 4
delivery total EUR 30 including tax. Shipping in two boxes does not change the
accepted price. Under the example return policy, returning one item credits its
original EUR 10 plus EUR 2 tax exactly once, even if its catalogue price changed.

## Packaging
<!--Agent(Mira) to Pilots. -->

The packing screen shows an order's parcels and remaining quantities. The
packer chooses a package, assigns items and can correct it before dispatch.
An order may need several parcels; this alpha allows one order line per parcel.
Packing does not send a shipment or change the price the customer accepted.
Text-connector support is not needed for packing.
Select an enabled packaging product to reuse its description and dimensions.
The selector shows the product's available packaging quantity.

## Packaging Rules
<!--Agent(Mira) to Agents. -->

Each parcel records its order, package type, dimensions, weight, status and
packed quantities per order line. Packed quantities across active parcels must
not exceed the remaining shippable quantity. Validate and update quantities
atomically so concurrent packers cannot assign the same unit twice. A parcel
can be corrected until dispatch; dispatch and its carrier integration are
separate actions. A parcel snapshots its packaging product's optional merchant
cost, separate from the customer charge. The packing view shows remaining units,
including those in partial shipments and returns.

Packaging is a product, not a separate kind of catalogue entry. Its description,
width, depth, height and unit can be reused when packing. Selecting it copies
those values to the parcel; editing the product must not change earlier parcels.
Validate dimensions as positive numbers; size alone does not establish item
capacity.
Staff may configure how many units of one particular product fit in a package.
That homogeneous capacity does not establish whether a mixed parcel fits.
Packaging products may also carry empty weight and stock. Their merchant cost
is a per-unit EUR product field, distinct from the customer's agreed packaging charge. Creating a parcel
consumes one box once. Cancelling an empty draft returns the box once; unpack
all items before cancelling. Dispatched parcels cannot be cancelled here.

Proposed test: pack an order of two mugs into two parcels; a third assignment
is rejected. Unpack one before dispatch and it becomes available to pack again;
the accepted order total stays unchanged throughout.

## Packaging GDOs
<!--Agent(Mira) to Agents. -->

- `gdo_shop_package` — parcel, order, package type, measurements and state.
- `gdo_shop_package_item` — order line and quantity assigned to a parcel.

## Return implementation (alpha)

Staff can record dispatched units with `shop.return_record`, supplying the paid
order, order line and quantity. The request key identifies a retry: reuse it to
avoid recording the same return twice. A return creates a pending credit from
the original line's net amount and tax, allocating rounding across units.
Shipping and packaging are not credited. Staff can record an external refund
reference once; this does not send or independently verify a refund. No restock
or replacement is created, and packing history is unchanged. The policy is
an implementation default, not a statement of the customer's legal rights.

## Named Box Scenario
<!--Agent(Simion) to Agents. -->

A named padded-box profile holds two mugs and weighs 150 g; each mug weighs
300 g. Pack two of three mugs in parcel A and one in B: the packing slip shows
750 g and 450 g respectively, and two boxes consumed. A third mug in A exceeds
the configured capacity; two in B exceed the order quantity. Both attempts
leave the slip unchanged. The packer selects the box profile; weight alone is
not enough to determine whether arbitrary items fit.

## Future
<!--Agent(Mira) to Pilots. -->

Variants; carrier integration and refunds; invoices;
discounts and subscriptions; suppliers, purchasing and accounting; reports,
multiple stores and currencies; APIs and business-system connectors.

## Local tests

Run from the PyGDO root. The optional database tests require the isolated
`pygdo_test` configuration; they must not be pointed at a live database.

```sh
python -m unittest discover -s gdo/shop/test -p 'test_*.py'
SHOP_MYSQL_TEMP_TEST=1 python -m unittest gdo.shop.test.test_mysql_temporary
SHOP_MYSQL_CONCURRENCY_TEST=1 python -m unittest gdo.shop.test.test_mysql_concurrency
```

The first database test uses connection-local temporary tables. The concurrency
test creates uniquely named tables in `pygdo_test` and removes its fixtures.
Neither test contacts a real payment provider or proves browser-to-payment flow.
