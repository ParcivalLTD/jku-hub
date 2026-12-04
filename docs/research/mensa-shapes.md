# menu.jku.at/api/menus (types only)

Public JSON that myJKU's Cockpit loads without a login (origin https://my.jku.at).
One entry per restaurant; captured on a Friday afternoon.

## JKU Mensa

```json
{
 "restaurant": {
  "id": "int",
  "name": "str",
  "street": "<pii>",
  "streetNr": "<pii>",
  "postalCode": "<pii>",
  "city": "<pii>",
  "phoneNr": "<pii>",
  "email": "<pii>",
  "imageUrl": "url",
  "homePageLink": "url",
  "toGo": "bool",
  "toGoInfo": "null",
  "preOrdering": "bool",
  "menuOpeningTimesDe": "str",
  "menuOpeningTimesEn": "str",
  "preOrderingInfo": "null",
  "openingHours": [
   {
    "id": "int",
    "openingDay": "str",
    "closed": "bool",
    "openingHours": [
     {
      "id": "int",
      "openFrom": "str",
      "openTo": "str"
     },
     "…len=1"
    ]
   },
   "…len=7"
  ]
 },
 "menuTypes": [],
 "menu": {
  "id": "int",
  "active": "bool",
  "restaurantMenuGroups": []
 },
 "closedReason": "null"
}
```

## KHG Mensa

```json
{
 "restaurant": {
  "id": "int",
  "name": "str",
  "street": "<pii>",
  "streetNr": "<pii>",
  "postalCode": "<pii>",
  "city": "<pii>",
  "phoneNr": "<pii>",
  "email": "<pii>",
  "imageUrl": "url",
  "homePageLink": "url",
  "toGo": "bool",
  "toGoInfo": "null",
  "preOrdering": "bool",
  "menuOpeningTimesDe": "str",
  "menuOpeningTimesEn": "str",
  "preOrderingInfo": "null",
  "openingHours": [
   {
    "id": "int",
    "openingDay": "str",
    "closed": "bool",
    "openingHours": [
     {
      "id": "int",
      "openFrom": "str",
      "openTo": "str"
     },
     "…len=1"
    ]
   },
   "…len=7"
  ]
 },
 "menuTypes": [
  {
   "menuTypeName": "str",
   "menu": {
    "id": "int",
    "sortOrder": "float",
    "prices": [
     {
      "id": "int",
      "price": "int",
      "description": "str",
      "sortOrder": "float"
     },
     "…len=5"
    ],
    "description": "null",
    "menuTypeName": "str",
    "date": "null",
    "menuTypeId": "int",
    "priceRequirement": "str",
    "groupedDishes": {
     "STARTER": [
      {
       "id": "int",
       "name": "str",
       "type": "enum:VEGETARIAN",
       "category": "enum:STARTER",
       "sortOrder": "float",
       "sides": "null",
       "kosher": "bool",
       "halal": "bool",
       "alternative": "null",
       "prices": [],
       "allergens": [],
       "menu": {
        "id": "int",
        "sortOrder": "null",
        "prices": "null",
        "description": "null",
        "menuTypeName": "null",
        "date": "null",
        "menuTypeId": "null",
        "priceRequirement": "null",
        "dishes": "null"
       },
       "restaurantMenu": "null",
       "dishTemplateId": "int"
      },
      "…len=2"
     ],
     "MAIN_COURSE": [
      {
       "id": "int",
       "name": "str",
       "type": "enum:VEGETARIAN",
       "category": "enum:MAIN_COURSE",
       "sortOrder": "float",
       "sides": "str",
       "kosher": "bool",
       "halal": "bool",
       "alternative": "null",
       "prices": [],
       "allergens": [],
       "menu": {
        "id": "int",
        "sortOrder": "null",
        "prices": "null",
        "description": "null",
        "menuTypeName": "null",
        "date": "null",
        "menuTypeId": "null",
        "priceRequirement": "null",
        "dishes": "null"
       },
       "restaurantMenu": "null",
       "dishTemplateId": "int"
      },
      "…len=1"
     ],
     "DESSERT": []
    }
   }
  },
  "…len=2"
 ],
 "menu": {
  "id": "int",
  "active": "bool",
  "restaurantMenuGroups": [
   {
    "id": "int",
    "name": "str",
    "sortOrder": "float",
    "dishes": [
     {
      "id": "int",
      "name": "str",
      "type": "enum:VEGETARIAN",
      "category": "enum:STARTER",
      "sortOrder": "float",
      "sides": "null",
      "kosher": "bool",
      "halal": "bool",
      "alternative": "null",
      "prices": [
       {
        "id": "int",
        "price": "int",
        "description": "null",
        "sortOrder": "float"
       },
       "…len=1"
      ],
      "allergens": [],
      "menu": "null",
      "restaurantMenu": "null",
      "dishTemplateId": "int"
     },
     "…len=2"
    ]
   },
   "…len=2"
  ]
 },
 "closedReason": "null"
}
```

## Teichwerk

```json
{
 "restaurant": {
  "id": "int",
  "name": "str",
  "street": "<pii>",
  "streetNr": "<pii>",
  "postalCode": "<pii>",
  "city": "<pii>",
  "phoneNr": "<pii>",
  "email": "<pii>",
  "imageUrl": "url",
  "homePageLink": "url",
  "toGo": "bool",
  "toGoInfo": "null",
  "preOrdering": "bool",
  "menuOpeningTimesDe": "null",
  "menuOpeningTimesEn": "null",
  "preOrderingInfo": "null",
  "openingHours": [
   {
    "id": "int",
    "openingDay": "str",
    "closed": "bool",
    "openingHours": [
     {
      "id": "int",
      "openFrom": "str",
      "openTo": "str"
     },
     "…len=1"
    ]
   },
   "…len=7"
  ]
 },
 "menuTypes": [],
 "menu": {
  "id": "int",
  "active": "bool",
  "restaurantMenuGroups": [
   {
    "id": "int",
    "name": "str",
    "sortOrder": "float",
    "dishes": [
     {
      "id": "int",
      "name": "str",
      "type": "enum:MEAT",
      "category": "enum:MAIN_COURSE",
      "sortOrder": "float",
      "sides": "str",
      "kosher": "bool",
      "halal": "bool",
      "alternative": "null",
      "prices": [
       {
        "id": "int",
        "price": "float",
        "description": "null",
        "sortOrder": "float"
       },
       "…len=1"
      ],
      "allergens": [],
      "menu": "null",
      "restaurantMenu": "null",
      "dishTemplateId": "int"
     },
     "…len=11"
    ]
   },
   "…len=4"
  ]
 },
 "closedReason": "null"
}
```
