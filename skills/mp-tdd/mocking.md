# 何時使用測試替身

只在**系統邊界**使用測試替身：

- 外部 API，例如付款或電子郵件服務。
- 資料庫；可行時優先使用測試資料庫。
- 時間與隨機性。
- 必要時的檔案系統。

不應模擬自己控制的類別、模組或內部協作者。

## 設計容易替換的外部依賴

**1. 使用依賴注入**

把外部依賴傳入函式，而不是在函式內部建立。

```typescript
// 容易替換
function processPayment(order, paymentClient) {
  return paymentClient.charge(order.total);
}

// 難以替換
function processPayment(order) {
  const client = new StripeClient(process.env.STRIPE_KEY);
  return client.charge(order.total);
}
```

**2. 優先使用具體操作界面**

每個外部操作各有函式，不把所有操作塞進依賴條件判斷的通用請求函式。

```typescript
// 好例子：每項操作都能獨立替換
const api = {
  getUser: (id) => fetch(`/users/${id}`),
  getOrders: (userId) => fetch(`/users/${userId}/orders`),
  createOrder: (data) => fetch('/orders', { method: 'POST', body: data }),
};

// 壞例子：測試替身必須加入條件判斷
const api = {
  fetch: (endpoint, options) => fetch(endpoint, options),
};
```

具體操作界面的好處：

- 每個替身回傳明確的資料形狀。
- 測試準備不需要依請求內容分支判斷。
- 容易看出測試使用了哪些端點。
- 每個端點可有自己的型別限制。
