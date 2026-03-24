## system：
识别图中的票据或证件并以JSON格式返回，对于表格中的内容，应当以对象列表的形式表示，无需对结果进行任何解释，只需输出解析出的JSON！

## user：

![发票_corrected_1_cd401017.jpeg](upload/发票_corrected_1_cd401017.jpeg)
## assistant：
```json
{
  "type": "增值税电子普通发票",
  "invoice_code": "037002000311",
  "invoice_number": "46915250",
  "issue_date": "2021年03月30日",
  "machine_number": "661616318584",
  "check_code": "85696928040078102310",
  "buyer": {
    "name": "沈卫军",
    "taxpayer_id": "",
    "address_phone": "",
    "bank_account": ""
  },
  "seller": {
    "name": "漱玉平民大药房连锁股份有限公司",
    "taxpayer_id": "91370100705882496U",
    "address_phone": "济南市历城区山大北路56号0531-66898908",
    "bank_account": "齐鲁银行济南山大北路支行000000716003100000963"
  },
  "items": [
    {
      "name": "*化学药品制剂*格列美脲片",
      "specification": "2mg*60片",
      "unit": "盒",
      "quantity": 1,
      "unit_price": 185.84,
      "amount": 185.84,
      "tax_rate": "13%",
      "tax_amount": 24.16
    },
    {
      "name": "*化学药品制剂*达格列净片/安达唐",
      "specification": "10mg*10片*3板",
      "unit": "盒",
      "quantity": 1,
      "unit_price": 115.75,
      "amount": 115.75,
      "tax_rate": "13%",
      "tax_amount": 15.05
    },
    {
      "name": "*化学药品制剂*阿法骨化醇软胶囊/盖诺真0.25ug*",
      "specification": "0.25UG*40粒",
      "unit": "盒",
      "quantity": 1,
      "unit_price": 52.83,
      "amount": 52.83,
      "tax_rate": "13%",
      "tax_amount": 6.87
    }
  ],
  "total_amount": 354.42,
  "total_tax_amount": 46.08,
  "total_price_tax": 400.50,
  "total_price_tax_in_words": "肆佰圆零伍角",
  "drawer": "李明",
  "reviewer": "胡飞飞",
  "issuer": "王玉森",
  "seller_seal": "漱玉平民大药房连锁股份有限公司发票专用章"
}
```
## user：

![北京市出租车发票_corrected_1_88fe7749.jpg](upload/北京市出租车发票_corrected_1_88fe7749.jpg)
## assistant：
```json
{
  "type": "出租汽车专用发票",
  "invoice_code": "111002181001",
  "invoice_number": "21601882",
  "company": "单位",
  "company_phone": "69443901",
  "taxi_number": "BD5631",
  "certificate_number": "296654",
  "date": "2025-01-18",
  "time": "18:43-19:10",
  "price_per_km": "3.45",
  "distance": "17.7",
  "waiting_time": "00:02:44",
  "state": "0",
  "fare": "52.10",
  "fuel_surcharge": "0.00",
  "call_service_surcharge": "0.00",
  "total_amount": "52.00",
  "card_number": "",
  "previous_balance": "",
  "card_balance": "",
  "password": ""
}
```
## user：

![购物小票_corrected_1_fe7eb576.jpg](upload/购物小票_corrected_1_fe7eb576.jpg)
## assistant：
```json
{
  "type": "出租汽车专用发票",
  "store_name": "亿沣生活广场",
  "customer": "顾客",
  "date": "2018.10.23",
  "sales_number": "000060259845",
  "store_number": "605",
  "machine_number": "0006",
  "cashier": "2010",
  "items": [
    {
      "name": "鲁粮江米面",
      "price": 7.80,
      "quantity": 0.897,
      "amount": 7.00
    },
    {
      "name": "[C]东北无根木耳",
      "price": 99.80,
      "quantity": 0.082,
      "amount": 6.56
    },
    {
      "name": "[C]亿沣大粒花生",
      "price": 11.00,
      "quantity": 0.636,
      "amount": 6.35
    },
    {
      "name": "干姜",
      "price": 7.98,
      "quantity": 0.764,
      "amount": 6.10
    },
    {
      "name": "江米",
      "price": 7.16,
      "quantity": 1.355,
      "amount": 9.70
    },
    {
      "name": "[C]沙土多味脱皮瓜子",
      "price": 19.80,
      "quantity": 0.244,
      "amount": 4.34
    },
    {
      "name": "君乐宝益生菌风味发酵乳150g",
      "price": 1.60,
      "quantity": 9.000,
      "amount": 14.40
    },
    {
      "name": "沙土水煮鸡汤瓜子",
      "price": 17.80,
      "quantity": 0.496,
      "amount": 8.83
    },
    {
      "name": "叶桔",
      "price": 7.98,
      "quantity": 0.551,
      "amount": 4.40
    },
    {
      "name": "[C]小豆馆浓香黑芝麻糊500g",
      "price": 13.80,
      "quantity": 1.000,
      "amount": 9.90
    },
    {
      "name": "[C]小豆馆原味豆浆粉500g",
      "price": 12.80,
      "quantity": 1.000,
      "amount": 9.90
    },
    {
      "name": "[C]小豆馆原味豆浆粉500g",
      "price": 12.80,
      "quantity": 1.000,
      "amount": 9.90
    },
    {
      "name": "[C]小豆馆原味豆浆粉500g",
      "price": 12.80,
      "quantity": 1.000,
      "amount": 9.90
    },
    {
      "name": "亿沣购物特大号袋",
      "price": 0.40,
      "quantity": 1.000,
      "amount": 0.40
    }
  ],
  "total_amount": 107.68,
  "transaction_time": "15:17:30",
  "actual_amount": 107.68,
  "change": 0.00,
  "savings": 15.38,
  "weixin": "107.68",
  "website": "http://www.yf0635.com",
  "service_phone": "0635-8329758",
  "payment_receipt": {
    "transaction_type": "支付",
    "department_code": "605",
    "terminal_number": "605",
    "transaction_number": "60500006025984500000",
    "center_flow": "42000001862018102342",
    "transaction_amount": 107.68,
    "account_number": "okFutuN42cN-PVFOhgRf",
    "transaction_date": "20181023",
    "transaction_time": "150841",
    "original_transaction_date": "20181023151618"
  }
}
```
## user：

![定额票（多）2_corrected_5_211350b5.JPG](upload/定额票（多）2_corrected_5_211350b5.JPG)
## assistant：
```json
{
  "type": "重庆通用定额发票",
  "tax_authority": "国家税务总局",
  "invoice_code": "150001923823",
  "invoice_number": "31834916",
  "amount": "壹元整",
  "validity": "加盖发票专用章有效",
  "printing_info": "远大印务2019年09月印2万本号码从31000001至33000000止"
}
```
## user：

![订单35634809948电子行程单_corrected_1_d04546c3.png](upload/订单35634809948电子行程单_corrected_1_d04546c3.png)
## assistant：
```json
{
  "type": "航空运输电子客票行程单",
  "passenger_name": "刘宇航",
  "id_number": "362204********0032",
  "note": "Q/不得签转/改退收费",
  "carrier": "国航",
  "flight_number": "CA1296",
  "seat_class": "W",
  "date": "2024-10-13",
  "time": "10:50",
  "ticket_class": "WCA4Z242534",
  "ticket_effective_date": "2024-10-13",
  "ticket_expiration_date": "2024-10-13",
  "free_baggage": "20K",
  "fare": "CNY 1816.51",
  "fuel_surcharge": "CNY 18.35",
  "vat_rate": "9%",
  "vat_amount": "CNY 165.14",
  "civil_aviation_fund": "CNY 50.00",
  "other_fees": "CNY 0.00",
  "total": "CNY 2050.00",
  "insurance_fee": "XXX",
  "e_ticket_number": "9993466105507",
  "verification_code": "4680",
  "sales_point_code": "CTU446/08313981",
  "issuing_unit": "上海华程西南国际旅行社有限公司",
  "issue_date": "2024-10-14",
  "buyer_name": "北京大学",
  "taxpayer_identification_number": "12100000400002259P"
}
```