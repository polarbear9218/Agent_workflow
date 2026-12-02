# 好測試與壞測試

## 好測試

**整合式驗證**：透過真實界面測試行為，不模擬內部實作。

```typescript
// 好例子：驗證可觀察的行為
test("使用者可以用有效購物車結帳", async () => {
  const cart = createCart();
  cart.add(product);
  const result = await checkout(cart, paymentMethod);
  expect(result.status).toBe("confirmed");
});
```

特徵：

- 驗證使用者或呼叫端在意的行為。
- 只使用公開界面。
- 能承受內部重構。
- 描述結果，不描述實作方法。
- 每個測試聚焦一個邏輯斷言。

## 壞測試

**測試內部細節**：測試與內部結構耦合。

```typescript
// 壞例子：驗證內部呼叫
test("結帳會呼叫 paymentService.process", async () => {
  const mockPayment = jest.mock(paymentService);
  await checkout(cart, payment);
  expect(mockPayment.process).toHaveBeenCalledWith(cart.total);
});
```

警訊：

- 模擬內部協作者。
- 測試私有方法。
- 對內部呼叫次數或順序做斷言。
- 行為沒有改變，重構卻讓測試失敗。
- 測試名稱描述實作方式，而不是外部行為。
- 繞過公開界面，用其他管道確認結果。

```typescript
// 壞例子：繞過界面查資料庫
test("建立使用者會存進資料庫", async () => {
  await createUser({ name: "Alice" });
  const row = await db.query("SELECT * FROM users WHERE name = ?", ["Alice"]);
  expect(row).toBeDefined();
});

// 好例子：透過公開界面驗證
test("建立後可以取得該使用者", async () => {
  const user = await createUser({ name: "Alice" });
  const retrieved = await getUser(user.id);
  expect(retrieved.name).toBe("Alice");
});
```

**同義反覆的測試**：預期值重述實作邏輯，使測試天生就會通過。

```typescript
// 壞例子：用和實作相同的方式重算預期值
test("計算各項商品總額", () => {
  const items = [{ price: 10 }, { price: 5 }];
  const expected = items.reduce((sum, i) => sum + i.price, 0);
  expect(calculateTotal(items)).toBe(expected);
});

// 好例子：使用獨立且已知的預期值
test("計算各項商品總額", () => {
  expect(calculateTotal([{ price: 10 }, { price: 5 }])).toBe(15);
});
```
