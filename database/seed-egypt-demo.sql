-- Optional Egyptian-market demo data. Run with psql -X, never as an init hook.
\set ON_ERROR_STOP on
\if :{?allow_egypt_demo}
\else
  \set allow_egypt_demo off
\endif
\if :allow_egypt_demo
\else
  DO $$ BEGIN RAISE EXCEPTION 'Explicit opt-in required (-v allow_egypt_demo=on)'; END $$;
\endif

BEGIN;
SET LOCAL search_path TO pg_catalog, public;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
SELECT pg_advisory_xact_lock(363, 20261218);

CREATE TEMP TABLE demo_accounts ON COMMIT DROP AS
SELECT role, n, format('%s-%s@dawak-egypt-demo.invalid', role, lpad(n::text, 2, '0')) AS email
FROM (SELECT 'patient' AS role, generate_series(1, 10) AS n
      UNION ALL SELECT 'pharmacy', generate_series(1, 26)) AS accounts;

-- An exact cohort may already exist. A partial or foreign namespace fails closed.
SELECT EXISTS (
    SELECT 1 FROM users WHERE lower(email) LIKE '%@dawak-egypt-demo.invalid'
) AS demo_exists \gset
\if :demo_exists
  DO $$
  BEGIN
    IF (SELECT count(*) FROM users WHERE lower(email) LIKE '%@dawak-egypt-demo.invalid') <> 36
       OR EXISTS (
           SELECT 1 FROM demo_accounts a
           LEFT JOIN users u ON u.email = a.email AND u.role = a.role
               AND u.full_name = initcap(a.role) || ' Demo ' || a.n
               AND u.phone = 'DEMO-' || left(a.role, 2) || '-' || a.n
           LEFT JOIN pharmacies p ON p.user_id = u.id
           WHERE u.id IS NULL OR (a.role = 'pharmacy' AND (
               p.id IS NULL OR p.address <> 'Fictional branch. No real street address or affiliation.'
               OR p.phone <> u.phone))
       ) THEN
        RAISE EXCEPTION 'Synthetic account namespace is incomplete or conflicts with existing data';
    END IF;
  END $$;
  \echo Egyptian demo cohort already exists. Existing rows and credentials are preserved.
\else

CREATE TEMP TABLE demo_catalog (
    n integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    family text NOT NULL,
    source_id integer NOT NULL UNIQUE,
    registration_no text NOT NULL,
    brand text NOT NULL,
    ingredient text NOT NULL,
    strength text NOT NULL,
    form text NOT NULL,
    manufacturer text NOT NULL,
    manufacturer_country text,
    imported integer NOT NULL CHECK (imported IN (0, 1)),
    registration_type text NOT NULL,
    UNIQUE (brand, ingredient, strength, form)
) ON COMMIT DROP;

INSERT INTO demo_catalog (family, source_id, registration_no, brand, ingredient, strength, form,
                          manufacturer, manufacturer_country, imported, registration_type)
VALUES
    ('Panadol', 2, '34504', 'Panadol extra with optizorb formulation', 'PARACETAMOL + CAFFEINE', '500 mg + 65 mg', 'Film Coated Tablets', 'Granules India Ltd.', 'India', 1, 'Imported'),
    ('Cataflam', 2511, '21856', 'CATAFLAM 25 mg', 'DICLOFENAC POTASSIUM', '25.000 mg', 'Sugar Coated Tablets', 'NOVARTIS PHARMA', 'Egypt', 0, 'Local'),
    ('Cataflam', 2522, '21231', 'Cataflam® 50 mg', 'DICLOFENAC POTASSIUM', '50.000 mg', 'Sugar Coated Tablets', 'NOVARTIS PHARMA', 'Egypt', 0, 'Under License'),
    ('Brufen', 6011, '23680', 'Brufen® Retard', 'IBUPROFEN', '800.000 mg', 'Modified Release Film Coated Tablets', 'Kahira Pharmaceuticals and Chemical Industries', 'Egypt', 0, 'Under License'),
    ('Brufen', 8648, '25081', 'Brufen cold', 'IBUPROFEN + PSEUDOEPHEDRINE HYDROCHLORIDE', '400 mg + 60 mg', 'Film Coated Tablets', 'Kahira Pharmaceuticals and Chemical Industries', 'Egypt', 0, 'Under License'),
    ('Augmentin', 2126, '31867', 'AUGMENTIN 1g/125mg adults', 'Amoxicillin trihydrate + CLAVULANIC ACID', '1.000 gm/125mg', 'Powder for Oral Suspension', 'GLAXO WELLCOM PRODUCTION-FRANCE', 'France', 1, 'Imported'),
    ('Augmentin', 5138, '25627', 'Augmentin Infant Drops', 'Amoxicillin trihydrate + CLAVULANIC ACID', '57.4 mg + 12.5 mg', 'Powder for Oral Suspension', 'Glaxo Wellcome Production ZI de la Peyenniere, Mayenne ,53100', 'France', 1, 'Imported'),
    ('Antinal', 5144, '24690', 'Antinal', 'NIFUROXAZIDE', '0.000 mg/5ml', 'Oral Suspension', 'amoun pharmaceuticals', 'Egypt', 0, 'Local'),
    ('Antinal', 5154, '24242', 'ANTINAL', 'NIFUROXAZIDE', '200.000 mg', 'Hard Gelatin Capsules', 'amoun pharmaceuticals', 'Egypt', 0, 'Local'),
    ('Congestal', 12, '27684', 'CONGESTAL DAY', 'PARACETAMOL + Phenylephrine Hydrochloride', '650.000 mg + 10.000 mg', 'Film Coated Tablets', 'SIGMA PHARMACEUTICAL INDUSTRIES', 'Egypt', 0, 'Local'),
    ('Congestal', 13, '21729', 'Congestal', 'chlorpheniramine maleate + PARACETAMOL + PSEUDOEPHEDRINE HYDROCHLORIDE', '4 mg + 650 mg + 60 mg', 'Tablets', 'SIGMA PHARMACEUTICAL INDUSTRIES', 'Egypt', 0, 'Local'),
    ('Zyrtec', 12822, '21861', 'Zyrtec', 'Cetirizine dihydrochloride', '10.000 mg/ml', 'Oral Drops', 'GLAXISMITHKLINE', 'Egypt', 0, 'Under License'),
    ('Zyrtec', 12823, '21860', 'Zyrtec', 'Cetirizine dihydrochloride', '5.000 mg', 'Oral Solution', 'GLAXO SMITHKLINE', 'Egypt', 0, 'Under License'),
    ('Concor', 9731, '25214', 'Concor 10 Plus', 'Bisoprolol Hemifumarate + HYDROCHLOROTHIAZIDE', '10 mg + 25 mg', 'Film Coated Tablets', 'Amoun pharmaceutical co.', 'Egypt', 0, 'Under License'),
    ('Glucophage', 2597, '23436', 'Glucophage 500 mg', 'METFORMIN HYDROCHLORIDE + METFORMIN', '500.000 mg', 'Film Coated Tablets', 'Minapharm company for pharmaceuticals &chemical industries', 'Egypt', 0, 'Under License'),
    ('Otrivin', 429, '20090', 'Otrivin Baby Saline', 'Sodium Chloride', '7.400 mg/ml', 'Nasal Drops', 'GLAXO SMITHKLINE-EGYPT', 'Egypt', 0, 'F-Toll'),
    ('Otrivin', 2152, '17841', 'OTRIVIN adult spray', 'XYLOMETAZOLINE HYDROCHLORIDE', '0.100 %', 'Nasal Drops', 'GLAXO SMITHKLINE-EGYPT', 'Egypt', 0, 'Under License'),
    ('Voltaren', 6017, '24002', 'Voltaren ® SR 100 mg', 'DICLOFENAC SODIUM', '100.000 mg', 'Sustained Release Film Coated Tablets', 'NOVARTIS PHARMA', 'Egypt', 0, 'Under License'),
    ('Voltaren', 6055, '22381', 'VOLTAREN', 'DICLOFENAC SODIUM', '100.000 mg', 'Rectal Suppositories', 'NOVARTIS PHARMA', 'Egypt', 0, 'Under License'),
    ('Adol', 2124, '24585', 'Adol extra', 'PARACETAMOL + CAFFEINE', '500 mg + 65 mg', 'Caplet', 'JULPHAR (GULF PHARMACEUTICAL INDUSTRIES) Digdaga street, Airport Road, P.O Box 997, Ras-al -Khaimah', 'United Arab Emirates', 1, 'Imported'),
    ('Doliprane', 4639, '34540', 'Doliprane', 'PARACETAMOL', '1000.000 mg', 'powder for oral solution in sachets', 'Opella Healthcare International SAS , 1360 Rue Edouard Branly 14100 Lisieux', 'France', 1, 'Imported'),
    ('Ketofan', 11558, '35133', 'Ketofan 150 mg', 'KETOPROFEN', '150.000 mg', 'SCORED TABLET', 'European Egyptian Pharmaceutical Industries', 'Egypt', 0, 'Local'),
    ('Ketolac', 11706, '19565', 'KETOLAC 10 mg', 'KETOROLAC', '10.000 mg', 'Film Coated Tablets', 'AMRIYA FOR PHARMACEUTICAL INDUSTRIES', 'Egypt', 0, 'Local'),
    ('Celebrex', 8608, '38460', 'Celebrex* 400 mg', 'CELECOXIB', '0.000 UnDefined', 'Hard Gelatin Capsules', 'Viatris Egypt', 'Egypt', 0, 'Under License'),
    ('Arcoxia', 5586, '35048', 'Arcoxia 120mg', 'ETORICOXIB', '120.000 mg', 'Film Coated Tablets', 'Rovi Pharma Industrial services S.A. via complutense 140, 28805 alcala de Henares Madrid', 'Spain', 1, 'Imported'),
    ('Mobic', 8395, '19314', 'MOBIC 7.5 mg', 'MELOXICAM', '7.500 mg', 'Tablets', 'Rottendorf Pharma GmbH, Ostenfelder Strasse 51 - 61, 59320 Ennigerloh', 'Germany', 1, 'Imported'),
    ('Feldene', 4153, '23709', 'FELDENE 20mg/ml ampoule', 'PIROXICAM', '20.000 mg/ml', 'Ampoule', 'GLOBAL PHARMACEUTICAL INDUSTRIES', 'Egypt', 0, 'Under License'),
    ('Xefo', 5356, '24760', 'XEFO RAPID', 'LORNOXICAM', '8.000 mg', 'Film Coated Tablets', 'HIKMA PHARMA', 'Egypt', 0, 'Under License'),
    ('Fastum', 7373, '18106', 'Fastum', 'KETOPROFEN', '2.500 %', 'Topical Gel', 'Minapharm company for pharmaceuticals &chemical industries', 'Egypt', 0, 'Under License'),
    ('Reparil', 6081, '24521', 'Reparil-Gel N', 'AESCIN + DIETHYLAMINE SALICYLATE', '1 gm + 5 gm', 'Topical Gel', 'Chemical Industries Development (CID)', 'Egypt', 0, 'Under License'),
    ('Flector', 10069, '31868', 'Flector EP Tissugel', 'diclofenac epolamine', '0.182 gm', 'Topical Patch', 'Altergon Italia s.r.i', 'Italy', 1, 'Imported'),
    ('Alphintern', 3561, '23670', 'ALPHINTERN', 'TRYPSIN + Alphachemotrypsin', '5.000 u katal + 14.000 u katal', 'Enteric Coated Tablet', 'amoun pharmaceuticals', 'Egypt', 0, 'Local'),
    ('Decancit', 4532, '27065', 'Decancit SR', 'PSEUDOEPHEDRINE HYDROCHLORIDE + Cetirizine HCl', '120 mg + 5 mg', 'Sustained Release Film Coated Tablets', 'APEX PHARMA', 'Egypt', 0, 'Local'),
    ('Aerius', 2270, '23712', 'Aerius*', 'DESLORATADINE', '5.000 mg', 'Film Coated Tablets', 'Organon Heist B.V. Industriepark 30, 2220 Heist-op-den-Berg', 'Belgium', 1, 'Imported'),
    ('Claritine', 5804, '37790', 'Claritine', 'LORATADINE', '5.000 mg', 'Chewable Tablets', 'Novartis Pharma S.A.E. 3 El Sawah St. El Amiria, Cairo, Egypt', 'Egypt', 0, 'Under License'),
    ('Fenistil', 10614, '23077', 'Fenistil Drops 1 mg / I ml', 'DIMETHINDENE MALEATE', '1.000 mg/ml', 'Oral Drops', 'NOVARTIS PHARMA', 'Egypt', 0, 'Under License'),
    ('Flixonase', 6534, '141', 'Flixonase', 'Fluticasone Propionate', '50.000 mcg/dose', 'Nasal Spray', 'Glaxo Wellcome,S.A. Avda. Extremadura ,3 09400 Aranda de Duero (Burgos)', 'Spain', 1, 'Imported'),
    ('Avamys', 4349, '26623', 'Avamys', 'Fluticasone Furoate', '27.500 mcg/actuation', 'Nasal Spray', 'Glaxo operations (UK) ltd (trading as Glaxo wellcome operations),Harmire road, Barnard Castle, County Durham, DL12 8DT', 'United Kingdom', 1, 'Imported'),
    ('Nasonex', 6752, '27644', 'Nasonex®', 'MOMETASONE FUROATE', '0.500 mg/gm', 'Nasal Spray,Suspension', 'Organon Heist B.V. Industriepark 30, 2220 Heist-op-den-Berg', 'Belgium', 1, 'Imported'),
    ('Rhinocort', 5579, '24718', 'Rhinocort Aqua 64 µg', 'BUDESONIDE', '64.000 mcg/dose', 'Nasal Spray', 'AstraZeneca AB Forskargatan 18, SE – 15185 Sodertalje', 'Sweden', 1, 'Imported'),
    ('Nasacort', 1463, '26720', 'Nasacort AQ', 'TRIAMCINOLONE ACETONIDE', '55.000 mcg/dose', 'Nasal Spray,Suspension', 'Recipharma HC Limited, LondonRoad,Holmes Chapel ,Crewe,CW4 8BE', 'United Kingdom', 1, 'Imported'),
    ('Bisolvon', 8487, '23792', 'Bisolvon', 'BROMHEXINE HCL', '4.000 mg/5ml', 'Syrup', 'Sanofi-Egypt', 'Egypt', 0, 'Under License'),
    ('Fluimucil', 9207, '28877', 'Fluimucil®', 'ACETYLCYSTEINE', '600.000 mg', 'Effervescent Tablet', 'Zambon Switzerland Ltd Via Industria 13 6814 Cadempino', 'Switzerland', 1, 'Imported'),
    ('Ventolin', 3451, '22775', 'Ventolin™ Evohaler™', 'Salbutamol Sulphate', '100.000 mcg/metered dose', 'Aerosol', 'Glaxo Welcome Production, Zone Industrielle No 2, 23 Rue La voisier, Evreux,F- 27000,', 'France', 1, 'Imported'),
    ('Seretide', 522, '22184', 'Seretide Accuhaler / Disckus 50/100 mcg', 'SALMETEROL + Fluticasone Propionate (micronized)', '50 mcg + 100 mcg', 'Inhalation Powder', 'Glaxo Wellcome Production-Zone lndustrielle No.2, 23 Rue La Voisier, 27000 EVREUX', 'France', 1, 'Imported'),
    ('Spiriva', 12446, '22402', 'SPIRIVA', 'TIOTROPIUM', '18.000 mcg', 'Inhalation Capsule', 'Boehringer Ingelheim Pharma GmbH &Co.KG, Binger strasse 173, 55216 Ingelheim am Rhein', 'Germany', 1, 'Imported'),
    ('Atrovent', 3639, '19530', 'Atrovent 250 mcg / 2 ml Unit Dose Vials', 'IPRATROPIUM BROMIDE', '250.000 mcg/2ml', 'Inhalation Solution', 'Laboratoire Unither , Escape Industriel Nord 151 Rue Andre Durouchez – CS 28028 80084 Amines Cedex 2', 'France', 1, 'Imported'),
    ('Foster', 11925, '30669', 'Foster', 'BECLOMETHASONE DIPROPIONATE + formoterol fumarate dihydrate', '100 mcg + 6 mcg', 'Pressurized Inhalation Solution', 'Chiesi Farmaceutici SPA, Via San Leonarado 96,-43122, Parma', 'Italy', 1, 'Imported'),
    ('Flixotide', 10379, '28223', 'Flixotide Diskus 100 mcg', 'Fluticasone Propionate (micronized)', '100.000 mcg', 'Inhalation Powder', 'Glaxo Wellcome Production-Zone lndustrielle No.2, 23 Rue La Voisier, 27000 EVREUX', 'France', 1, 'Imported'),
    ('Controloc', 9762, '23327', 'CONTROLOC 20mg', 'PANTOPRAZOLE', '20.000 mg', 'Gastro resistant tablet', 'Takeda GmbH, Production site Oranienburg LehnitzstaBe 70-98,16515 Oranienburg', 'Germany', 1, 'Imported'),
    ('Pantoloc', 1960, '21292', 'PANTOLOC', 'PANTOPRAZOLE', '20.000 mg', 'Enteric Coated Tablet', 'Medical Union Pharmaceuticals (MUP)', 'Egypt', 0, 'Local'),
    ('Pariet', 6133, '21322', 'PARIET 20mg', 'RABEPRAZOLE SODIUM', '20.000 mg', 'Gastro resistant tablet', 'Bushu pharmaceuticals ltd -japan', 'Japan', 1, 'Imported'),
    ('Gaviscon', 783, '35474', 'Gaviscon Double Action Liquid sachets', 'CALCIUM CARBONATE + SODIUM ALGINATE + SODIUM BICARBONATE', '325 mg + 500 mg + 213 mg', 'Oral Suspension in sachets', 'Reckitt Benckiser Healthcare (UK) Limited , Dansom lane , Hull HU8 7DS', 'United Kingdom', 1, 'Imported'),
    ('Motilium', 12284, '18078', 'Motilium® 10mg', 'Domperidone', '10.000 mg', 'Film Coated Tablets', 'Minapharm company for pharmaceuticals &chemical industries', 'Egypt', 0, 'Under License'),
    ('Buscopan', 1984, '11600', 'Buscopan®', 'HYOSCINE-N-BUTYLBROMIDE', '10.000 mg', 'Sugar Coated Tablets', 'Servier Egypt Industries Limited', 'Egypt', 0, 'Under License'),
    ('Coloverin', 9654, '24862', 'COLOVERIN A', 'MEBEVERINE HYDROCHLORIDE + CHLORDIAZEPOXIDE', '135 mg + 5 mg', 'Film Coated Tablets', 'Chemipharm Pharmaceutical Industries', 'Egypt', 0, 'Local'),
    ('Digestin', 10322, '18744', 'Digestin', 'PAPAIN + SANZYME 3500', '100 mg + 30 mg', 'Film Coated Tablets', 'Islamic company for pharmaceuticals,chemicals and medical appliances ( Pharco Pharmaceuticals)', 'Egypt', 0, 'Local'),
    ('Creon', 9927, '31473', 'Creon 25000', 'LIPASE + AMYLASE + PROTEASE', '25.000 unit + 18.000 unit + 1.000 unit', 'Hard Gelatin Capsules', 'ABBOTT LABORATORIES Ltd', 'Germany', 1, 'Imported'),
    ('Spasmomen', 1353, '18931', 'Spasmomen', 'OTILONIUM BROMIDE', '40.000 mg', 'Film Coated Tablets', 'Minapharm company for pharmaceuticals &chemical industries', 'Egypt', 0, 'Under License'),
    ('Lacteol', 788, '23922', 'Lacteol Fort Sachet 340 mg', 'LACTOBACILLUS', '340.000 mg', 'Powder for Oral Suspension', 'The Tenth of Ramadan for Pharmaceutical Industries and Diagnostic Reagents "RAMEDA"', 'Egypt', 0, 'Bulk'),
    ('Duphalac', 3102, '32926', 'Duphalac Sticks', 'LACTULOSE', '667.000 mg/ml', 'Syrup', 'Abbott Biological B.V. Veerweg 12-8121 AA Olst', 'The Netherlands', 1, 'Imported'),
    ('Flagyl', 2687, '19943', 'Flagyl®', 'METRONIDAZOLE', '2.500 gm/100ml', 'Oral Suspension', 'Sanofi-Egypt', 'Egypt', 0, 'Under License'),
    ('Zithromax', 12203, '34464', 'Zithromax', 'AZITHROMYCIN', '500.000 mg', 'Film Coated Tablets', 'Haupt Pharma Latina S.r.l, Borgo San Michele s.s 156 Km 47,600-04100 Latina', 'Italy', 1, 'Imported'),
    ('Daktarin', 2988, '17752', 'Daktarin®‎', 'MICONAZOLE', '20.000 mg/gm', 'Oral Gel', 'Janssen Pharmaceutica NV, Turnhoutseweg 30, B – 2340 Beerse', 'Belgium', 1, 'Imported'),
    ('Tobradex', 2014, '24370', 'Tobradex®', 'DEXAMETHASONE + TOBRAMYCIN', '1 mg + 3 mg', 'Ophthalmic Suspension', 'Novartis Manufacturing NV-Rijksweg 14,2870 Puurs Sint Amands', 'Belgium', 1, 'Imported'),
    ('Daivobet', 2833, '32745', 'Daivobet', 'CALCIPOTRIOL + BETAMETHASONE DIPROPIONATE', '50 mcg + 0.5 mg', 'Topical Gel', 'LEO Laboratories Ltd. (LEO Pharma), 285 Cashel Road, Dublin 12', 'Ireland', 1, 'Imported'),
    ('Elidel', 10257, '22452', 'Elidel', 'PIMECROLIMUS', '1.000 %', 'Topical Cream', 'MEDA Manufacturing , Avenue J. F. kennedy 33700 Merignac', 'France', 1, 'Imported'),
    ('Roaccutane', 524, '20066', 'Roaccutane 20 mg', 'ISOTRETINOIN', '20.000 mg', 'Soft Gelatin Capsule', 'Catalent Germany Eberbach GmbH, Gammelsbacherstrasse 2 69412 Eberbach', 'Germany', 1, 'Imported'),
    ('Zocor', 9841, '192', 'Zocor 10 mg', 'SIMVASTATIN', '10.000 mg', 'Film Coated Tablets', 'Merck Sharp and Dohme , Limited, Shotton Lane , Cramlington, Northumberland NE233JU', 'United Kingdom', 1, 'Imported'),
    ('Plendil', 10340, '23889', 'PLENDIL', 'FELODIPINE', '10.000 mg', 'Prolonged Release Film coated Tablet', 'ASTRA ZENECA PHARMACEUTICAL COMPANY LIMITED -CHINA', 'China', 1, 'Imported'),
    ('Micardis', 5944, '26409', 'Micardis Plus 80mg/25mg', 'HYDROCHLOROTHIAZIDE + TELMISARTAN', '25 mg + 80 mg', 'Bilayer Tablet', 'Rottendorf Pharma GmbH, Ostenfelder Strasse 51 - 61, 59320 Ennigerloh', 'Germany', 1, 'Imported'),
    ('Cozaar', 19, '19460', 'COZAAR 50 mg', 'LOSARTAN POTASSIUM', '50.000 mg', 'Film Coated Tablets', 'Organon Pharma (UK) Ltd., Shotton Lane, Cramlington, Northumberland NE- 23 3ju', 'United Kingdom', 1, 'Imported'),
    ('Dilatrend', 7358, '18846', 'DILATREND 25mg tab.', 'CARVEDILOL', '25.000 mg', 'Tablets', 'Delpharm Milano S.rl. Via Carnevale, 1-20090 Segrate (MI)', 'Italy', 1, 'Imported'),
    ('Plavix', 7600, '35300', 'Plavix 300mg', 'CLOPIDOGREL', '300.000 mg', 'Film Coated Tablets', 'Sanofi Winthrop Industrie, 1, rue de la Vierge, Ambares and Lagrave, F-33565 Carbon Blanc cedex', 'France', 1, 'Imported'),
    ('Xarelto', 5846, '31419', 'Xarelto 2.5mg', 'Rivaroxaban micronized', '2.500 mg', 'Film Coated Tablets', 'BAYER PHARMA AG-GERMANY', 'Germany', 1, 'Imported'),
    ('Januvia', 4923, '32136', 'Januvia', 'SITAGLIPTIN', '50.000 mg', 'Film Coated Tablets', 'Organon Pharma (UK) Ltd., Shotton Lane, Cramlington, Northumberland NE- 23 3ju', 'United Kingdom', 1, 'Imported'),
    ('Galvus', 3681, '29425', 'Galvus Met® 50/500 mg', 'Vildagliptin + METFORMIN HYDROCHLORIDE', '50 mg + 500 mg', 'Film Coated Tablets', 'Novartis Saglik, Gida Ve Tarim Urunleri San. VE Tic. A.S, yenisehir Mah. Ihlara Vadisi Sokak No:2 34912 Pendik , Istanbul', 'Turkey', 1, 'Imported'),
    ('Forxiga', 11985, '31518', 'Forxiga', 'DAPAGLIFLOZIN', '10.000 mg', 'Film Coated Tablets', 'Astrazenca Pharmaceuticals LP,4601 Highway 62 East,Mount Vernon,IN 47620', 'United States Of America', 1, 'Imported'),
    ('Jardiance', 4478, '31480', 'Jardiance', 'EMPAGLIFLOZIN', '25.000 mg', 'Film Coated Tablets', 'Rottendorf Pharma GmbH, Ostenfelder Strasse 51 - 61, 59320 Ennigerloh', 'Germany', 1, 'Imported'),
    ('Synjardy', 5707, '32636', 'Synjardy 5mg/ 1000 mg.', 'EMPAGLIFLOZIN + METFORMIN HYDROCHLORIDE', '5 mg + 1000 mg', 'Film Coated Tablets', 'Boehringer Ingelheim Hellas Single Member S.A, 5th km Paiania- Markopoulo, Koropi Attiki,19441', 'Greece', 1, 'Imported'),
    ('Trajenta', 2895, '30678', 'Trajenta', 'Linagliptin', '5.000 mg', 'Film Coated Tablets', 'Boehringer Ingelheim Hellas Single Member S.A, 5th km Paiania- Markopoulo, Koropi Attiki,19441', 'Greece', 1, 'Imported'),
    ('Actos', 1796, '25581', 'ACTOS 30mg', 'PIOGLITAZONE', '30.000 mg', 'Tablets', 'ARAB PHARMACEUTICAL MANUFACTURING CO-JORDAN', 'Jordan', 1, 'Imported'),
    ('Eltroxin', 10886, '21120', 'Eltroxin 50 mcg', 'LEVOTHYROXINE SODIUM', '50.000 mcg', 'Tablets', 'Aspen Bad Oldesloe GmbH ,Industriestrasse 32-36 D-23843 Bad Oldesloe', 'Germany', 1, 'Imported'),
    ('Dostinex', 10533, '22190', 'Dostinex®', 'CABERGOLINE', '0.500 mg', 'Tablets', 'Pfizer Italia S.r.l. Localita Marino del Tronto,63100 Ascoli Piceno (AP)', 'Italy', 1, 'Imported'),
    ('Cyclogest', 9430, '26005', 'Cyclogest 400mg', 'PROGESTERONE', '400.000 mg', 'rectal or vaginal pessaries', 'Accord UK Limited, Whiddon Valley, Barnstaple, EX32 8NS', 'United Kingdom', 1, 'Imported'),
    ('Yasmin', 6614, '22642', 'YASMIN', 'ETHINYL ESTRADIOL + DROSPIRENONE', '0.030 mg + 3.000 mg', 'Film Coated Tablets', 'Bayer Weimar Gmbh and Co.KG Dobereinerstrasse 20, 99427 Weimar', 'Germany', 1, 'Imported'),
    ('Yaz', 12831, '30340', 'Yaz', 'DROSPIRENONE + ETHINYL ESTRADIOL', '3.000 mg + 0.020 mg', 'Film Coated Tablets', 'BAYER WEIMAR GmbH & Co.KG-Germany', 'Germany', 1, 'Imported'),
    ('Cerazette', 7967, '27803', 'Cerazette®', 'DESOGESTREL', '0.075 mg', 'Film Coated Tablets', 'N.V.organon,Kloosterstraat 6,5349 AB Oss', 'The Netherlands', 1, 'Imported'),
    ('Gynera', 11352, '18468', 'Gynera', 'ETHINYL ESTRADIOL + GESTODENE', '0.030 mg + 0.075 mg', 'Coated Tablet', 'Bayer Weimar Gmbh and Co.KG Dobereinerstrasse 20, 99427 Weimar', 'Germany', 1, 'Imported'),
    ('Visanne', 4852, '28876', 'VISANNE', 'DIENOGEST', '2.000 mg', 'Tablets', 'BAYER WEIMAR GmbH & Co.KG-Germany', 'Germany', 1, 'Imported'),
    ('Ferose', 11589, '21922', 'FEROSE', 'IRON', '50.000 mg/5ml', 'Syrup', 'SPIMACO - SAUDI ARABIA', 'Saudi Arabia', 1, 'Imported'),
    ('One-Alpha', 3555, '24207', 'One-Alpha', 'ALFACALCIDOL', '0.500 mcg', 'Soft Gelatin Capsule', 'Leo Pharma A/S Industriparken 55, 2750 Ballerup', 'Denmark', 1, 'Imported'),
    ('Xalatan', 3217, '20600', 'Xalatan™', 'LATANOPROST', '50.000 mcg/ml', 'Eye Drops,Solution', 'Pfizer Manufacturing Belgium NV Rijksweg 12 2870 Puurs-Sint-Amands', 'Belgium', 1, 'Imported'),
    ('Travatan', 6839, '23018', 'Travatan', 'TRAVOPROST', '0.004 mg/ml', 'Eye Drops', 'Novartis Manufacturing NV-Rijksweg 14,2870 Puurs Sint Amands', 'Belgium', 1, 'Imported'),
    ('Azopt', 8311, '21572', 'Azopt®', 'BRINZOLAMIDE', '10.000 mg/ml', 'Ophthalmic Suspension', 'S.A. Alcon-Couvreur N.V., Rijksweg 14, B 2870 Puurs', 'Belgium', 1, 'Imported'),
    ('Vigamox', 4309, '24799', 'Vigamox®', 'MOXIFLOXACIN', '0.500 %', 'sterile ophthalmic solution', 'Novartis Manufacturing NV-Rijksweg 14,2870 Puurs Sint Amands', 'Belgium', 1, 'Imported'),
    ('Nevanac', 4481, '26998', 'NEVANAC', 'Nepafenac', '1.000 mg/ml', 'Ophthalmic Suspension', 'Alcon Couvreur -Belgium', 'Belgium', 1, 'Imported'),
    ('Betaserc', 6494, '30791', 'Betaserc', 'BETAHISTINE DIHYDROCHLORIDE', '24.000 mg', 'Tablets', 'Abbott Healthcare Products B.V. , C.J. van Houtenlaan 36 NL-1381 CP Weesp', 'The Netherlands', 1, 'Imported'),
    ('Keppra', 11210, '26640', 'KEPPRA 100mg/1ml', 'LEVETIRACETAM', '100.000 mg/ml', 'Oral Solution', 'NEXT PHARMA S.A.S-FRANCE', 'France', 1, 'Imported'),
    ('Trileptal', 11241, '25471', 'Trileptal®', 'OXCARBAZEPINE', '60.000 mg/ml', 'Oral Suspension', 'Delpharm Huningue S.A.S., 26 rue de la Chapelle, 68330 Huningue', 'France', 1, 'Imported'),
    ('Lamictal', 4593, '22583', 'LAMICTAL', 'LAMOTRIGINE', '2.000 mg', 'Chewable Tablets', 'GlaxoSmithkline LLC-1011 Arendell Avenue Zebulon,North Carolina,27597', 'United States Of America', 1, 'Imported'),
    ('Topamax', 3993, '22495', 'Topamax® 100 mg', 'TOPIRAMATE', '100.000 mg', 'Film Coated Tablets', 'Cilag AG , Hochstrasse 201 8200 Schaffhausen', 'Switzerland', 1, 'Imported'),
    ('Cymbalta', 3655, '26162', 'Cymbalta® 60mg', 'DULOXETINE + Duloxetine hydrochloride', '60.000 mg', 'Gastro Resistant Hard Capsules', 'Lilly del Caribe, Inc., 12.6 KM 65th Infantry Road (PR01), Carolina , PUERTO RICO 00985', 'United States Of America', 1, 'Imported'),
    ('Cipralex', 3446, '22909', 'CIPRALEX', 'ESCITALOPRAM', '10.000 mg', 'Film Coated Tablets', 'H. Lundbeck A/S, Ottiliavej 9, 2500 Valby', 'Denmark', 1, 'Imported'),
    ('Prozac', 12799, '18778', 'Prozac®', 'FLUOXETINE', '20.000 mg', 'Hard Gelatin Capsules', 'Patheon France, 40 boulevard de Champaret, 38300 Bourgoin Jallieu', 'France', 1, 'Imported'),
    ('Seroxat', 11522, '25629', 'Seroxat CR 12.5 mg', 'PAROXETINE', '12.500 mg', 'Enteric Film Coated Tablet', 'Bora Pharmaceutical Services, Inc – 7333 Mississauga Road, Mississauga, Ontario Canada, L5N6L4', 'Canada', 1, 'Imported'),
    ('Remeron', 10946, '21774', 'Remeron®', 'MIRTAZAPINE', '30.000 mg', 'Film Coated Tablets', 'Organon Pharma (UK) Ltd., Shotton Lane, Cramlington, Northumberland NE- 23 3ju', 'United Kingdom', 1, 'Imported'),
    ('Brintellix', 8682, '31470', 'Brintellix 20', 'VORTIOXETINE', '20.000 mg', 'Film Coated Tablets', 'H. Lundbeck A/S, Ottiliavej 9, 2500 Valby', 'Denmark', 1, 'Imported'),
    ('Sinemet', 10954, '188', 'SINEMET', 'LEVODOPA + CARBIDOPA', '275.000 mg', 'Tablets', 'Savio industrial S.R.L,( fab.pavia ) via Emilia, 21-27100 pavia', 'Italy', 1, 'Imported'),
    ('Sifrol', 11975, '22913', 'Sifrol 0.18 mg', 'PRAMIPEXOLE', '0.180 mg', 'Tablets', 'Boehringer Ingelheim Pharma GmbH &Co.KG, Binger strasse 173, 55216 Ingelheim am Rhein', 'Germany', 1, 'Imported'),
    ('Exelon', 1343, '26207', 'Exelon® patch 5', 'RIVASTIGMINE', '9.000 mg/Patch', 'Transdermal Patch', 'LTS Lohmann Therapie – systeme AG, Lohmannstrasse 2, 56626 Andernach', 'Germany', 1, 'Imported'),
    ('Ebixa', 8446, '24564', 'EBIXA 10 mg', 'MEMANTINE', '10.000 mg', 'Film Coated Tablets', 'Rottendorf Pharma GmbH, Ostenfelder Strasse 51-61, Ennigerloh, 59320', 'Germany', 1, 'Imported'),
    ('Avodart', 6461, '25343', 'Avodart', 'DUTASTERIDE', '0.500 mg', 'Soft Gelatin Capsule', 'GlaxoSmithKline Pharmaceuticals SA , Ul. Grunwaldzka 189,Poznan 60-322', 'Poland', 1, 'Imported'),
    ('Omnic', 8809, '27000', 'Omnic Ocas™ 0.4', 'Tamsulosin HCl', '0.400 mg', 'Prolonged Release Film coated Tablet', 'Delpharm Meppel B.V. Hogemaat 2, 7942 JG Meppel, The Netherlands', 'The Netherlands', 1, 'Imported'),
    ('Xatral', 7227, '27538', 'Xatral XL®', 'ALFUZOCIN HYDROCHLORIDE', '10.000 mg', 'Prolonged release tablets', 'Sanofi winthrop industries , 30-36 , Avenue Gustave Eiffel 37100 Tours', 'France', 1, 'Imported'),
    ('Proscar', 8820, '23564', 'PROSCAR', 'FINASTERIDE', '5.000 mg', 'Film Coated Tablets', 'Aiac International Pharma LLC , Road #2 Kilometer 60.3 , Sabana Hoyos, Arecibo, PR 00688', 'Puerto Rico', 1, 'Imported'),
    ('Detrusitol', 5960, '25336', 'Detrusitol ® retard', 'TOLTERODINE', '4.000 mg', 'Prolonged Release Hard Gelatin Capsules', 'Catalent Pharma Solutions LLC, 1100 Enterprise Drive, Winchester, Kentucky 40391', 'United States Of America', 1, 'Imported'),
    ('Betmiga', 8285, '31347', 'Betmiga 50mg', 'MIRABEGRON', '50.000 mg', 'Prolonged release tablets', 'Avara Pharmaceutical Technologies Inc., 3300 Marshall Avenue, Norman, OK 73072', 'United States Of America', 1, 'Imported'),
    ('Levitra', 11713, '26446', 'LEVITRA', 'VARDENAFIL', '20.000 mg', 'Film Coated Tablets', 'BAYER PHARMA AG-GERMANY', 'Germany', 1, 'Imported'),
    ('Adol', 2177, '19770', 'Adol', 'PARACETAMOL', '500.000 mg', 'Caplet', 'JULPHAR (GULF PHARMACEUTICAL INDUSTRIES) Digdaga street, Airport Road, P.O Box 997, Ras-al -Khaimah', 'United Arab Emirates', 1, 'Imported');

-- Non-Werkzeug sentinel disables password login until individual operator provisioning.
INSERT INTO users (full_name, email, password_hash, phone, role)
SELECT initcap(role) || ' Demo ' || n, email, '!', 'DEMO-' || left(role, 2) || '-' || n, role
FROM demo_accounts
ORDER BY role, n;

INSERT INTO pharmacies (user_id, name, address, area, phone, status)
SELECT u.id,
       (ARRAY['El Ezaby', 'Seif', 'Roshdy', '19011', 'Misr Pharmacies'])[1 + ((a.n - 1) % 5)]
           || ' - Fictional demo branch ' || lpad(a.n::text, 2, '0'),
       'Fictional branch. No real street address or affiliation.',
       (ARRAY['Smouha, Alexandria', 'Sidi Gaber, Alexandria', 'Roushdy, Alexandria',
              'Louran, Alexandria', 'Miami, Alexandria', 'Agami, Alexandria',
              'Maadi, Cairo', 'Nasr City, Cairo', 'Heliopolis, Cairo',
              'New Cairo, Cairo', 'Zamalek, Cairo', 'Shubra, Cairo'])[1 + ((a.n - 1) % 12)],
       u.phone, CASE WHEN a.n <= 24 THEN 'approved' ELSE 'pending' END
FROM demo_accounts a JOIN users u USING (email)
WHERE a.role = 'pharmacy'
ORDER BY a.n;

-- Reuse an identical approved catalog row when present. Never update an existing row.
INSERT INTO medications (brand_name, generic_name, strength, dosage_form, manufacturer,
                         country_of_origin, status)
SELECT brand, ingredient, strength, form, manufacturer, coalesce(manufacturer_country, ''), 'approved'
FROM demo_catalog c
WHERE NOT EXISTS (
    SELECT 1 FROM medications m
    WHERE (m.brand_name, m.generic_name, m.strength, m.dosage_form, m.manufacturer, m.country_of_origin, m.status)
        = (c.brand, c.ingredient, c.strength, c.form, c.manufacturer, coalesce(c.manufacturer_country, ''), 'approved')
)
ORDER BY n;

CREATE TEMP TABLE demo_medications (
    n integer PRIMARY KEY,
    medication_id bigint UNIQUE NOT NULL
) ON COMMIT DROP;
INSERT INTO demo_medications
SELECT c.n, min(m.id)
FROM demo_catalog c JOIN medications m
ON (m.brand_name, m.generic_name, m.strength, m.dosage_form, m.manufacturer, m.country_of_origin, m.status)
 = (c.brand, c.ingredient, c.strength, c.form, c.manufacturer, coalesce(c.manufacturer_country, ''), 'approved')
GROUP BY c.n;

CREATE TEMP TABLE demo_stock ON COMMIT DROP AS
SELECT
    m.medication_id, m.n, slot,
    CASE WHEN slot = 3 AND m.n % 8 = 0 THEN 25 + ((m.n / 8) % 2)
         ELSE 1 + ((m.n - 1 + 6 * slot) % 24) END AS branch,
    (45 + (m.n * 17 + slot * 13) % 620 + slot * 0.50)::numeric(10,2) AS price,
    CASE WHEN (m.n + slot) % 11 = 0 THEN 0
         WHEN (m.n + slot) % 7 = 0 THEN 1 + (m.n % 3)
         ELSE 6 + (m.n * 3 + slot * 7) % 65 END AS stock,
    CASE WHEN (m.n + slot) % 8 = 0 THEN interval '96 hours'
         ELSE ((m.n + slot) % 24) * interval '1 hour' END AS age
FROM demo_medications m CROSS JOIN generate_series(0, 3) AS slot;

CREATE TEMP TABLE demo_reservations ON COMMIT DROP AS
SELECT n, slot, row_number() OVER (ORDER BY n, slot)::integer AS number
FROM demo_stock WHERE stock >= 6 AND age < interval '48 hours' AND branch <= 24
ORDER BY n, slot
LIMIT 36;

INSERT INTO inventory_listings (pharmacy_id, medication_id, price, quantity_on_hand,
                                quantity_reserved, last_verified_at)
SELECT p.id, s.medication_id, s.price, s.stock,
       CASE WHEN r.number % 4 = 1 THEN 1 ELSE 0 END,
       CURRENT_TIMESTAMP - s.age
FROM demo_stock s
JOIN demo_accounts a ON a.role = 'pharmacy' AND a.n = s.branch
JOIN users u USING (email)
JOIN pharmacies p ON p.user_id = u.id
LEFT JOIN demo_reservations r ON r.n = s.n AND r.slot = s.slot
ORDER BY s.n, s.slot;

INSERT INTO reservations (patient_id, inventory_listing_id, quantity, unit_price, status)
SELECT patient.id, i.id, 1, s.price,
       (ARRAY['pending', 'confirmed', 'rejected', 'completed'])[1 + (r.number % 4)]
FROM demo_reservations r
JOIN demo_stock s USING (n, slot)
JOIN demo_accounts branch ON branch.role = 'pharmacy' AND branch.n = s.branch
JOIN users owner ON owner.email = branch.email
JOIN pharmacies p ON p.user_id = owner.id
JOIN inventory_listings i ON i.pharmacy_id = p.id AND i.medication_id = s.medication_id
JOIN demo_accounts a ON a.role = 'patient' AND a.n = 1 + ((r.number - 1) % 10)
JOIN users patient ON patient.email = a.email
ORDER BY r.number;
\endif
COMMIT;
