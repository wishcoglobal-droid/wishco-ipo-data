"""One-time seed of past exchange OFS (owner's sheet tab 'OFS Desk Data', read 9 Dec 2026) + Dec 2026 notices.
Fields: id, company, nse, bse, exch, seller, kind (govt|promoter|other), T, T1, floor, cut, prev, size_cr, rq (retail max qty),
nr_x, r_x, rdisc (retail discount: '10' = Rs 10 per share, '5%' = 5 per cent), after d1/d5/d20 % vs retail cut-off (Dhan history in the sheet)."""
S = [
 # id, company, nse, bse, exch, seller, kind, T, T1, floor, cut, prev, size_cr, rq, nr_x, r_x, rdisc, d1, d5, d20
 ('acl-2026-01','Andhra Cements Ltd','ACL','','NSE, BSE','Sagar Cements Ltd (promoter)','promoter','2026-01-09','2026-01-12',72,72,69.09,54,2777,None,None,'',-5.22,-14.5,-17.44),
 ('east-india-drums-2026-01','East India Drums & Barrels Manufacturing Ltd','','523874','BSE','Madhav Jayesh Valia (promoter)','promoter','2026-01-14','2026-01-16',125,125,119.17,9.23,1600,None,None,'',-9.77,-17.98,-16.58),
 ('hindzinc-2026-01','Hindustan Zinc Ltd','HINDZINC','','NSE, BSE','Vedanta Ltd (promoter)','promoter','2026-01-28','2026-01-29',685,685,726.6,3259.03,291,1.0,None,'',-8.25,-6.68,-9.63),
 ('aanchal-ispat-2026-02','Aanchal Ispat Ltd','','538812','BSE','Mukesh Goel','promoter','2026-02-03','2026-02-04',50,53.45,None,2.83,3741,None,None,'',None,None,None),
 ('indigrid-2026-02','IndiGrid Infrastructure Trust (InvIT units)','INDIGRID','540565','NSE, BSE','Government of Singapore (GIC)','other','2026-02-05','2026-02-06',160.5,161,163.03,1124.95,1242,None,None,'',1.81,3.32,2.5),
 ('bhel-2026-02','Bharat Heavy Electricals Ltd','BHEL','','NSE, BSE','President of India (GoI)','govt','2026-02-11','2026-02-12',254,255.3,276.1,4422.22,783,2.3,None,'',0.18,-0.59,1.25),
 ('irfc-2026-02','Indian Railway Finance Corporation Ltd','IRFC','','NSE, BSE','President of India (GoI)','govt','2026-02-25','2026-02-26',104,104,104.43,5436.5,1923,0.95,0.016,'',-0.43,-4.36,-16.12),
 ('clcind-2026-03','CLC Industries Ltd','CLCIND','','NSE, BSE','Manjeet Cotton Pvt Ltd (promoter)','promoter','2026-03-17','2026-03-18',17,38.1,None,0.88,5249,None,None,'',None,None,None),
 ('acl-2026-03','Andhra Cements Ltd','ACL','','NSE, BSE','Sagar Cements Ltd (promoter)','promoter','2026-03-17','2026-03-18',52,53.5,50.99,34.72,3738,None,None,'',0.67,-17.61,4.06),
 ('east-india-drums-2026-03','East India Drums & Barrels Manufacturing Ltd','','523874','BSE','Madhav Jayesh Valia (promoter)','promoter','2026-03-17','2026-03-18',125,125,115,36.36,1600,None,None,'',-7.92,-18.32,-14.37),
 ('swandef-2026-03','Swan Defence and Heavy Industries Ltd','SWANDEF','533107','NSE, BSE','Hazel Infra Ltd (promoter)','promoter','2026-03-18','2026-03-19',1900,1900,2399.7,501.36,105,1.1955,None,'',None,None,None),
 ('eastsilk-2026-03','Eastern Silk Industries Ltd','EASTSILK','','NSE','Baumann Dekor Pvt Ltd (promoter)','promoter','2026-03-18','2026-03-19',63,63,None,1.58,3174,None,None,'',None,None,None),
 ('hmaagro-2026-04','HMA Agro Industries Ltd','HMAAGRO','','BSE','Promoters (Qureshi family)','promoter','2026-04-09','2026-04-10',18,20.71,None,59.73,9657,None,None,'',None,None,None),
 ('string-metaverse-2026-04','String Metaverse Ltd','','534535','BSE','Promoter group (Spacenet Enterprises and others)','promoter','2026-04-21','2026-04-22',66,66.15,None,25.15,3023,1.49,4.95,'',None,None,None),
 ('centralbk-2026-05','Central Bank of India','CENTRALBK','','NSE, BSE','President of India (GoI)','govt','2026-05-22','2026-05-25',31,31,None,2244.75,6451,2.35,1.2773,'',None,None,None),
 ('coalindia-2026-05','Coal India Ltd','COALINDIA','','NSE, BSE','President of India (GoI)','govt','2026-05-27','2026-05-29',412,447.1,463.05,5078.09,447,4.0717,1.3029,'',None,None,None),
 ('nhpc-2026-06','NHPC Ltd','NHPC','','NSE, BSE','President of India (GoI)','govt','2026-06-02','2026-06-03',71,71.5,None,4279.18,2797,1.7369,1.9049,'',None,None,None),
 ('nlcindia-2026-06','NLC India Ltd','NLCINDIA','','NSE, BSE','President of India (GoI)','govt','2026-06-09','2026-06-10',303,323.1,335.65,1260.45,619,5.22,0.0856,'',None,None,None),
 ('gicre-2026-06','General Insurance Corporation of India','GICRE','','NSE, BSE','President of India (GoI)','govt','2026-06-16','2026-06-17',352,352.2,388.35,3087.74,567,1.2968,0.0462,'',None,None,None),
 ('bosch-hcil-2026-06','Bosch Home Comfort India Ltd','BOSCH-HCIL','523398','NSE, BSE','Bosch Global Software Technologies (promoter)','promoter','2026-06-18','2026-06-19',1150,1377,None,249.16,145,4.4588,0.7699,'',None,None,None),
 ('riddhi-siddhi-2026-06','Riddhi Siddhi Gluco Biols Ltd','','524480','BSE','Vital Connections LLP (promoter group)','promoter','2026-06-22','2026-06-23',730,750,None,60.11,266,None,None,'',None,None,None),
 ('irfc-2026-06','Indian Railway Finance Corporation Ltd','IRFC','','NSE, BSE','President of India (GoI)','govt','2026-06-24','2026-06-25',91,91,None,2212.09,2197,1.86,0.4139,'',None,None,None),
 ('cochinship-2026-07','Cochin Shipyard Ltd','COCHINSHIP','','NSE, BSE','President of India (GoI)','govt','2026-07-07','2026-07-08',1400,1415,None,1856.3,141,3.52,0.0876,'',None,None,None),
 ('lici-2026-08','Life Insurance Corporation of India','LICI','','NSE, BSE','President of India (GoI)','govt','2026-08-04','2026-08-05',382,383.1,None,31409.94,536,3.3186,0.6943,'10',None,None,None),
 ('hindcopper-2026-08','Hindustan Copper Ltd','HINDCOPPER','','NSE, BSE','President of India (GoI)','govt','2026-08-25','2026-08-26',514,520,None,2982.3,384,3.41,7.259,'',None,None,None),
 ('east-india-drums-2026-08','East India Drums & Barrels Manufacturing Ltd','','523874','BSE','Madhav Jayesh Valia (promoter)','promoter','2026-08-25','2026-08-26',95,95,108,27.62,2105,None,None,'',None,None,None),
 ('krt-2026-08','Knowledge Realty Trust (REIT units)','KRT','','NSE, BSE','Blackstone sponsor group','other','2026-08-31','2026-09-01',108,108.51,None,11988,1843,None,None,'',None,None,None),
 ('seitinvit-2026-09','Sustainable Energy Infra Trust (InvIT units)','SEITINVIT','','NSE','Asian Infrastructure Investment Bank','other','2026-09-24','',120,None,124,583.2,None,None,None,'',None,None,None),
 ('shreejispg-2026-11','Shreeji Shipping Global Ltd','SHREEJISPG','','NSE','Promoter Ashokkumar Haridas Lal','promoter','2026-11-03','2026-11-04',835,841.6,873.65,363.23,237,None,None,'',2.64,4.71,None),
 ('lotusdev-2026-11','Sri Lotus Developers and Realty Ltd','LOTUSDEV','544469','NSE, BSE','Promoter Anand Kamalnayan Pandit','promoter','2026-11-03','2026-11-04',240,240,245.9,691.1,833,None,None,'',-2.42,-6.37,None),
 ('harig-2026-12','Harig Crankshafts Ltd','','','BSE','Palika Towns LLP (promoter)','promoter','2026-12-07','2026-12-08',58,None,None,3.05,None,None,None,'',None,None,None),
 ('sail-2026-12','Steel Authority of India Ltd (SAIL)','SAIL','500113','NSE, BSE','President of India (GoI)','govt','2026-12-10','2026-12-11',148,None,162.25,4279,None,None,None,'',None,None,None),
]
T1C = {'acl-2026-01': (67.6, 69.09), 'east-india-drums-2026-01': (118.7, 119.17), 'hindzinc-2026-01': (715.2, 727.2),
       'indigrid-2026-02': (163.64, 163.03), 'bhel-2026-02': (260.6, 276.1), 'irfc-2026-02': (103.23, 109.44),
       'acl-2026-03': (53.91, 50.99), 'east-india-drums-2026-03': (114.5, 114.95), 'shreejispg-2026-11': (871.15, 873.65),
       'lotusdev-2026-11': (231.2, 248.03)}   # (close on the retail day, close the day before T) from the sheet's Dhan history
EXTRA = {
 'harig-2026-12': {'total_shares': 525000, 'retail_shares': 52500, 'methodology': 'Proportionate, single clearing price (per filing)',
                   'sources': ['https://www.multibagg.ai/market-pulse/articles/harig-crankshafts-rs58-mps-ofs-announcement-cmx8z2gw8001o2kqabr4p4lmz']},
 'sail-2026-12': {'base_size_cr': 2140, 'greenshoe': True, 'dates_note': 'T / T+1 dates expected (10 / 11 Dec) - confirm from the exchange notice',
                  'note': 'Floor Rs 148, about 8.8% below the 9 Dec NSE close of Rs 162.25. Base about Rs 2,140 Cr, about Rs 4,279 Cr with greenshoe.',
                  'sources': ['https://www.goodreturns.in/news/sail-share-price-in-focus-as-government-launches-ofs-check-floor-price-offer-size-and-all-details-1552599.html']},
 'lici-2026-08': {'note': 'Retail and employees got Rs 10 per share off the cut-off'},
 'hindzinc-2026-01': {'total_x': 2.367},
}
K = 'id company nse bse exch seller kind T T1 floor cut prev size_cr rq nr_x r_x rdisc d1 d5 d20'.split()


def records():
    out = []
    for t in S:
        r = {k: v for k, v in zip(K, t) if v not in (None, '')}
        r.update(EXTRA.get(r['id'], {}))
        if r['id'] in T1C:
            r['t1c'], r['pre'] = T1C[r['id']]
        r['src'] = 'seed'
        out.append(r)
    return out
