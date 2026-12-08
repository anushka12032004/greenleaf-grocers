# Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ SALES : "creates (cashier)"
    SALES ||--|{ SALE_ITEMS : contains
    PRODUCTS ||--o{ SALE_ITEMS : "sold as"
    SUPPLIERS ||--o{ PRODUCTS : supplies

    USERS {
        int user_id PK
        text username UK
        text password_hash
        text role "admin | cashier"
    }
    SUPPLIERS {
        int supplier_id PK
        text name
        text phone
        text email
    }
    PRODUCTS {
        int product_id PK
        text name
        text category
        real unit_price "CHECK > 0"
        int stock_qty "CHECK >= 0"
        int reorder_level "CHECK >= 0"
        text expiry_date
        int supplier_id FK
    }
    SALES {
        int sale_id PK
        text sale_date
        text sale_time
        int user_id FK
        real subtotal
        real discount_percent "CHECK 0..100"
        real total_amount
    }
    SALE_ITEMS {
        int sale_item_id PK
        int sale_id FK
        int product_id FK
        int quantity "CHECK > 0"
        real price "price at time of sale"
    }
```

## Normalisation notes
- **1NF:** every column holds one value; a bill's lines live in `sale_items`, not in a list inside `sales`.
- **2NF / 3NF:** product facts (name, category, current price) exist only in `products`; supplier facts only in `suppliers`; the cashier's name only in `users`. `sale_items.price` is deliberately stored as the price *at the time of sale*, so later price changes never rewrite old bills.
- **Integrity:** primary keys, foreign keys (`PRAGMA foreign_keys = ON`), `CHECK` constraints for non-negative stock and valid discounts, `ON DELETE RESTRICT` so products with sales history cannot be deleted, and indexes on date, sale and product columns.
