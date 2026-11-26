"""The three physical designs of one six-entity logical model
(customer, seller, category, product, order, order item).

Every design implements the same seven operations with identical semantics
(see docs/SPEC.md), so results are comparable:

  place_order(order_id, customer_id, lines)  insert an order with its lines (unit price = current price)
  read_order(order_id)                       full order with customer, product title, category and seller names
  update_order(order_id)                     +1 quantity on line 1 and recompute the order total
  cancel_order(order_id)                     set status 'cancelled'
  order_history(customer_id, n=10)           the customer's n latest orders with their lines
  price_update(product_id, new_price)        change the catalogue price and re-price the lines of
                                             'pending' orders containing the product (+ their totals)
  top_sellers(since, n=10)                   top n products by units sold since a date (not cancelled)

read_order / order_history / top_sellers return the same normalised Python
structure in every design (tests/test_equivalence.py checks this).
"""
from .mongo_embedded import MongoEmbedded
from .mongo_referenced import MongoReferenced
from .mysql_normalised import MySQLNormalised

DESIGNS = {"normalised": MySQLNormalised, "referenced": MongoReferenced, "embedded": MongoEmbedded}
