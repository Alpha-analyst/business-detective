# Real data: UCI Online Retail

`online_retail.csv` is the UCI "Online Retail" dataset (Chen, Sain and Guo, 2012; UCI Machine Learning Repository,
https://doi.org/10.24432/C5BW33, CC BY 4.0): 541,909 invoice lines from a UK online gift retailer, Dec 2010 to Dec 2011,
prices in pounds sterling. It is not stored here (48 MB). Download it, save it as CSV with its original column names
(InvoiceNo, StockCode, Description, Quantity, InvoiceDate, UnitPrice, CustomerID, Country) at this path, and run
`pytest tests/test_real_retail.py`.

`uci_q2_q3_check.csv` was prepared by hand as an answer key: gross sales (lines with positive quantity and positive
price) by quarter, country and stock code for 2011 Q2 and Q3.
