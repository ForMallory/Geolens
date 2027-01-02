import test from 'node:test'
import assert from 'node:assert/strict'
import {capitalQuestions,countryMapCodes,createCapitalDeck,distanceKm} from '../src/composables/capitalPractice.ts'
test('195-country whitelist: 193 UN members and 2 observers, no extra entries',()=>{
 assert.equal(capitalQuestions.length,195)
 assert.equal(new Set(capitalQuestions.map(x=>x.id)).size,195)
 assert.equal(new Set(capitalQuestions.map(x=>x.country)).size,195)
 const banned=/台湾|香港|澳门|科索沃|格陵兰|波多黎各|西撒哈拉|关岛|库克群岛|纽埃/
 assert.ok(capitalQuestions.every(q=>!banned.test(q.country)&&!['TW','HK','MO','XK','GL','PR','EH','GU','CK','NU'].includes(q.id)&&Number.isFinite(q.latitude)&&Math.abs(q.latitude)<=85&&Number.isFinite(q.longitude)&&Math.abs(q.longitude)<=180&&q.source.startsWith('https://')&&q.coordinateSource.startsWith('https://')))
 assert.ok(!countryMapCodes.some(c=>['TWN','HKG','MAC','XKX','GRL','PRI','ESH','GUM','COK','NIU'].includes(c)))
 const q=id=>capitalQuestions.find(x=>x.id===id)
 assert.deepEqual(['CN','US','JP','ZA','BO','NL','PS','GQ','NR','BI','TZ','MY','BJ','CI'].map(id=>q(id).city),['北京','华盛顿','东京','比勒陀利亚','拉巴斯','海牙','拉马拉','拉帕斯','亚伦','基特加','多多马','布特拉加亚','科托努','阿比让'])
 assert.ok(Math.abs(q('CN').latitude-39.9)<.2&&Math.abs(q('CN').longitude-116.4)<.2)
 assert.ok(Math.abs(q('US').latitude-38.9)<.2&&Math.abs(q('US').longitude+77.04)<.2)
 assert.ok(Math.abs(q('JP').latitude-35.68)<.2&&Math.abs(q('JP').longitude-139.76)<.2)
})
test('unlimited shuffled repeat without duplicate or immediate cycle repeat',()=>{
 const d=createCapitalDeck(()=>.5);const first=Array.from({length:195},()=>d.next().id);const second=Array.from({length:195},()=>d.next().id)
 assert.equal(new Set(first).size,195);assert.equal(new Set(second).size,195);assert.notEqual(first.at(-1),second[0])
})
test('great-circle distance at same, dateline, quarter circle and antipodes',()=>{
 const p=(latitude,longitude)=>({latitude,longitude})
 assert.equal(distanceKm(p(0,0),p(0,0)),0)
 assert.ok(Math.abs(distanceKm(p(0,179),p(0,-179))-222.39)<.1)
 assert.ok(Math.abs(distanceKm(p(0,0),p(0,90))-10007.56)<.1)
 assert.ok(Math.abs(distanceKm(p(0,0),p(0,180))-20015.11)<.1)
})

// Current membership codes from UN Digital Library dataset 4082085, 2026-08-17 (name_status=ms).
const UN_MEMBERS='AFG AGO ALB AND ARE ARG ARM ATG AUS AUT AZE BDI BEL BEN BFA BGD BGR BHR BHS BIH BLR BLZ BOL BRA BRB BRN BTN BWA CAF CAN CHE CHL CHN CIV CMR COD COG COL COM CPV CRI CUB CYP CZE DEU DJI DMA DNK DOM DZA ECU EGY ERI ESP EST ETH FIN FJI FRA FSM GAB GBR GEO GHA GIN GMB GNB GNQ GRC GRD GTM GUY HND HRV HTI HUN IDN IND IRL IRN IRQ ISL ISR ITA JAM JOR JPN KAZ KEN KGZ KHM KIR KNA KOR KWT LAO LBN LBR LBY LCA LIE LKA LSO LTU LUX LVA MAR MCO MDA MDG MDV MEX MHL MKD MLI MLT MMR MNE MNG MOZ MRT MUS MWI MYS NAM NER NGA NIC NLD NOR NPL NRU NZL OMN PAK PAN PER PHL PLW PNG POL PRK PRT PRY QAT ROU RUS RWA SAU SDN SEN SGP SLB SLE SLV SMR SOM SRB SSD STP SUR SVK SVN SWE SWZ SYC SYR TCD TGO THA TJK TKM TLS TON TTO TUN TUR TUV TZA UGA UKR URY USA UZB VCT VEN VNM VUT WSM YEM ZAF ZMB ZWE'.split(' ')
test('exactly the UN membership list plus the two observer states',()=>{
 const members=capitalQuestions.filter(q=>!['VA','PS'].includes(q.id)).map(q=>q.mapCode==='SDS'?'SSD':q.mapCode).sort()
 assert.deepEqual(members,UN_MEMBERS)
 assert.deepEqual(capitalQuestions.filter(q=>['VA','PS'].includes(q.id)).map(q=>q.id).sort(),['PS','VA'])
})
