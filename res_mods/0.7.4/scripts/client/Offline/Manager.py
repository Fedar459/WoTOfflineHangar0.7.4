import BigWorld
import new
import traceback
import AccountCommands
import account_helpers.AccountSettings as AS
from ConnectionManager import connectionManager
from PlayerEvents import g_playerEvents
from items import tankmen
from constants import ACCOUNT_ATTR
_modules_inventory = {}
_modules_by_type   = {}
_shop_prices_cache = {}
_vehicle_equipments = {}
_vehicle_shells     = {}
def _build_shop_prices():
    global _shop_prices_cache
    if _shop_prices_cache:
        return _shop_prices_cache
    try:
        import ResMgr, nations
        from items import vehicles as _veh, ITEM_TYPE_INDICES as _ITI, _xml, SIMPLE_ITEM_TYPE_INDICES
        from nations import AVAILABLE_NAMES, INDICES
        result = {}
        import nations as _nations
        none_idx = _nations.NONE_INDEX
        result[none_idx] = {
            _ITI['optionalDevice']: ({}, set()),
            _ITI['equipment']:      ({}, set()),
        }
        for commonKey, (typeName, cacheFunc) in {
            'optional_devices': ('optionalDevice', _veh.g_cache.optionalDevices),
            'equipments':       ('equipment',      _veh.g_cache.equipments),
        }.items():
            xmlPath = _veh._VEHICLE_TYPE_XML_PATH + 'common/' + commonKey + '.xml'
            section = ResMgr.openSection(xmlPath)
            if section is None: continue
            for odName, odSection in section.items():
                try:
                    ctx = (None, xmlPath + '/' + odName)
                    oid  = _xml.readInt(ctx, odSection, 'id')
                    price = _xml.readPrice(ctx, odSection, 'price')
                    dev  = cacheFunc()[oid]
                    result[none_idx][_ITI[typeName]][0][dev.compactDescr] = price
                except: pass
            ResMgr.purge(xmlPath, True)
        for nationIdx in INDICES.values():
            try:
                nationName = AVAILABLE_NAMES[nationIdx]
            except (IndexError, KeyError):
                continue
            result[nationIdx] = dict((t, ({}, set())) for t in SIMPLE_ITEM_TYPE_INDICES)
            result[nationIdx][_ITI['vehicle']] = ({}, set())
            listXmlPath  = _veh._VEHICLE_TYPE_XML_PATH + nationName + '/list.xml'
            listSection  = ResMgr.openSection(listXmlPath)
            if listSection is None: continue
            turretsIDs = ResMgr.openSection(_veh._VEHICLE_TYPE_XML_PATH + nationName + '/components/turrets.xml')
            chassisIDs = ResMgr.openSection(_veh._VEHICLE_TYPE_XML_PATH + nationName + '/components/chassis.xml')
            turretsIDs = turretsIDs['ids'] if turretsIDs else None
            chassisIDs = chassisIDs['ids'] if chassisIDs else None
            for vname, vsection in listSection.items():
                try:
                    ctx   = (None, listXmlPath + '/' + vname)
                    vid   = _xml.readInt(ctx, vsection, 'id', 0, 255)
                    price = _xml.readPrice(ctx, vsection, 'price')
                    result[nationIdx][_ITI['vehicle']][0][vid] = price
                    xmlVehPath = _veh._VEHICLE_TYPE_XML_PATH + nationName + '/' + vname + '.xml'
                    vehSec = ResMgr.openSection(xmlVehPath)
                    if vehSec and turretsIDs:
                        for tname, tsec in vehSec['turrets0'].items():
                            try:
                                tid   = _xml.readInt(ctx, turretsIDs, tname)
                                tprice = _xml.readPrice(ctx, tsec, 'price')
                                turret = _veh.g_cache.turrets(nationIdx)[tid]
                                result[nationIdx][_ITI['vehicleTurret']][0][turret['compactDescr']] = tprice
                            except: pass
                    if vehSec and chassisIDs:
                        for cname, csec in vehSec['chassis'].items():
                            try:
                                cid    = _xml.readInt(ctx, chassisIDs, cname)
                                cprice = _xml.readPrice(ctx, csec, 'price')
                                ch     = _veh.g_cache.chassis(nationIdx)[cid]
                                result[nationIdx][_ITI['vehicleChassis']][0][ch['compactDescr']] = cprice
                            except: pass
                    if vehSec:
                        ResMgr.purge(xmlVehPath, True)
                except: pass
            for compKey, (typeName, cacheFunc) in {
                'guns':    ('vehicleGun',    _veh.g_cache.guns),
                'engines': ('vehicleEngine', _veh.g_cache.engines),
                'radios':  ('vehicleRadio',  _veh.g_cache.radios),
            }.items():
                xmlPath = _veh._VEHICLE_TYPE_XML_PATH + nationName + '/components/' + compKey + '.xml'
                sec = ResMgr.openSection(xmlPath)
                if sec is None: continue
                ids_sec  = sec['ids']
                shared   = sec['shared']
                if not ids_sec or not shared: continue
                for mname, msec in shared.items():
                    try:
                        ctx   = (None, xmlPath + '/' + mname)
                        mid   = _xml.readInt(ctx, ids_sec, mname)
                        price = _xml.readPrice(ctx, msec, 'price')
                        mod   = cacheFunc(nationIdx)[mid]
                        result[nationIdx][_ITI[typeName]][0][mod['compactDescr']] = price
                    except: pass
                ResMgr.purge(xmlPath, True)
            xmlPath = _veh._VEHICLE_TYPE_XML_PATH + nationName + '/components/shells.xml'
            sec = ResMgr.openSection(xmlPath)
            if sec:
                for mname, msec in sec.items():
                    if mname == 'icons': continue
                    try:
                        ctx   = (None, xmlPath + '/' + mname)
                        mid   = _xml.readInt(ctx, msec, 'id')
                        price = _xml.readPrice(ctx, msec, 'price')
                        shell = _veh.g_cache.shells(nationIdx)[mid]
                        result[nationIdx][_ITI['shell']][0][shell['compactDescr']] = price
                    except: pass
                ResMgr.purge(xmlPath, True)

        _shop_prices_cache = result
    except Exception:
        import traceback; traceback.print_exc()
    return _shop_prices_cache
def init_offline():
    from gui.Scaleform import VoiceChatInterface
    VoiceChatInterface.g_instance._VoiceChatInterface__state = 2
    print "[OFFLINE] World of Tanks Start ! "
    import Account as _Acct

    _orig_PA_init = _Acct.PlayerAccount.__init__

    def _safe_PA_init(self):
        try:
            _orig_PA_init(self)
        except KeyError as _e:
            if 'file_server' not in str(_e):
                raise
            import Account as _A
            if _A.g_accountRepository is None:
                _A.g_accountRepository = _A._AccountRepository(
                    getattr(self, 'name', 'offline_account'), {}
                )
            repo = _A.g_accountRepository
            self.contactInfo          = repo.contactInfo
            self.syncData             = repo.syncData
            self.inventory            = repo.inventory
            self.stats                = repo.stats
            self.trader               = repo.trader
            self.shop                 = repo.shop
            self.dossierCache         = repo.dossierCache
            self.customFilesCache     = repo.customFilesCache
            self.syncData.setAccount(self)
            self.inventory.setAccount(self)
            self.stats.setAccount(self)
            self.trader.setAccount(self)
            self.shop.setAccount(self)
            self.dossierCache.setAccount(self)
            self.isLongDisconnectedFromCenter = False
            self.prebattle             = None
            self.prebattleAutoInvites  = repo.prebattleAutoInvites
            self.prebattleInvites      = repo.prebattleInvites
            self.clanMembers           = repo.clanMembers
            self.isInQueue             = False
            self._PlayerAccount__onCmdResponse    = {}
            self._PlayerAccount__onStreamComplete = {}
            print "[OFFLINE] PlayerAccount.__init__ patched OK (file_server fix)"

    _Acct.PlayerAccount.__init__ = _safe_PA_init

    def fake_connect(*args, **kwargs):
        global _modules_inventory, _modules_by_type
        _vehicle_equipments.clear()
        _vehicle_shells.clear()

        try:
            connectionManager.connectionStatusCallbacks(1, 'LOGGED_ON', '')

            try:
                from gui import SoundGroups
                if SoundGroups.g_instance: SoundGroups.g_instance.stopAll()
            except: pass

            spaceID = BigWorld.createSpace()
            from items import vehicles
            import nations
            from items import ITEM_TYPE_INDICES
            
            _VEHICLE_IDX  = ITEM_TYPE_INDICES['vehicle']      
            _CHASSIS_IDX  = ITEM_TYPE_INDICES['vehicleChassis']
            _TURRET_IDX   = ITEM_TYPE_INDICES['vehicleTurret']
            _GUN_IDX      = ITEM_TYPE_INDICES['vehicleGun']
            _ENGINE_IDX   = ITEM_TYPE_INDICES['vehicleEngine']
            _RADIO_IDX    = ITEM_TYPE_INDICES['vehicleRadio']
            _OPTDEV_IDX   = ITEM_TYPE_INDICES['optionalDevice']
            _EQUIP_IDX    = ITEM_TYPE_INDICES['equipment']
            _SHELL_IDX    = ITEM_TYPE_INDICES['shell']
            _TANKMAN_IDX  = ITEM_TYPE_INDICES['tankman']
	   
            tank_list = [
                'ussr:MS-1','ussr:A-32','ussr:AT-1','ussr:BT-2','ussr:BT-7','ussr:Churchill_LL','ussr:GAZ-74b','ussr:IS',
                'ussr:IS-3','ussr:IS-4','ussr:IS-7','ussr:ISU-152','ussr:KV','ussr:KV-1s','ussr:KV-3','ussr:KV-220',
                'ussr:M3_Stuart_LL','ussr:Matilda_II_LL','ussr:A-20','ussr:Object_212','ussr:Object_704','ussr:S-51','ussr:SU-5','ussr:SU-8',
                'ussr:SU-14','ussr:SU-18','ussr:SU-26','ussr:SU-76','ussr:SU-85','ussr:SU-100','ussr:SU-152','ussr:T-26',
                'ussr:T-28','ussr:T-34','ussr:T-34-85','ussr:T-43','ussr:T-44','ussr:T-46','ussr:T-54','ussr:Valentine_LL',
                'ussr:Object_261','ussr:KV-13','ussr:T-50','ussr:T_50_2','ussr:T-127','ussr:BT-SV','ussr:KV-5',
                'ussr:KV-220_action','ussr:KV1','ussr:KV2','ussr:T150','ussr:KV4','ussr:SU_85I','ussr:IS8',
                'ussr:ST_I','ussr:SU-85','ussr:Tetrarch_LL',
                
                'germany:B-1bis_captured','germany:Bison_I','germany:Ferdinand','germany:G_Panther','germany:Sturmpanzer_II','germany:G_Tiger','germany:G20_Marder_II','germany:Grille',
                'germany:H39_captured','germany:Hetzer','germany:Hummel','germany:JagdPanther','germany:JagdPzIV','germany:JagdTiger','germany:Ltraktor','germany:Maus',
                'germany:Panther_II','germany:PanzerJager_I','germany:Pz35t','germany:Pz38t','germany:PzII','germany:PzII_Luchs','germany:PzIII','germany:PzIII_A',
                'germany:PzIII_IV','germany:PzIV','germany:PzV','germany:PzV_PzIV','germany:PzV_PzIV_ausf_Alfa','germany:PzVI','germany:PzVIB_Tiger_II','germany:StuGIII',
                'germany:VK1602','germany:VK3001H','germany:VK3001P','germany:VK3002DB','germany:VK3601H','germany:VK4502P','germany:Wespe',
                'germany:G_E','germany:E-50','germany:E-75','germany:E-100','germany:PzVI_Tiger_P','germany:Lowe','germany:T-15','germany:T-25','germany:S35_captured',
                'germany:Pz38_NA','germany:PzII_J','germany:VK2801','germany:VK4502A','germany:PzIV_Hydro','germany:White_Tiger',
                'germany:JagdTiger_SdKfz_185',
                
                'usa:M2_lt','usa:M2_med','usa:M3_Grant','usa:M3_Stuart','usa:M4_Sherman','usa:M4A3E8_Sherman','usa:M5_Stuart','usa:M6',
                'usa:M7_med','usa:M7_Priest','usa:M12','usa:M37','usa:M40M43','usa:M41','usa:Pershing','usa:Ram-II',
                'usa:T1_Cunningham','usa:T1_hvy','usa:T2_lt','usa:T2_med','usa:T14','usa:T20','usa:T23',
                'usa:T29','usa:T30','usa:T32','usa:T34_hvy','usa:T57','usa:T92','usa:M4A2E4','usa:M46_Patton','usa:M24_Chaffee',
                'usa:T18','usa:T82','usa:T40','usa:M10_Wolverine','usa:M36_Slagger','usa:T25_AT','usa:T28','usa:T95','usa:M22_Locust','usa:Sherman_Jumbo',
                'usa:M6A2E1','usa:MTLS-1G14','usa:M103','usa:T110','usa:M8A1','usa:T49',
                'usa:M18_Hellcat','usa:T25_2','usa:T28_Prototype',
                
                'france:AMX_12t','france:AMX_13_75','france:AMX_13_90','france:AMX_50_100','france:AMX_50_120','france:AMX_M4_1945','france:AMX38','france:AMX40',
                'france:ARL_44','france:B1','france:Bat_Chatillon25t','france:BDR_G1B','france:D1','france:D2','france:F10_AMX_50B','france:Hotchkiss_H35',
                'france:Lorraine40t','france:RenaultFT','france:_105_leFH18B2','france:FCM_36Pak40',
                
                'china:Ch01_Type59','china:Ch02_Type62','china:Ch03_WZ-111','china:Ch01_Type59_Gold',
            ]

            my_garage = {}
            veh_cds   = {}
            for i, name in enumerate(tank_list):
                invID = i + 1
                my_garage[invID] = name
                try:
                    veh_cds[invID] = vehicles.VehicleDescr(typeName=name).makeCompactDescr()
                except Exception as e:
                    print "[OFFLINE] Error loading %s: %s" % (name, e)

            all_unlocks = []
            for nID in range(len(nations.NAMES)):
                try:
                    vList = vehicles.g_list.getList(nID)
                    for vID in vList.keys():
                        all_unlocks.append(vehicles.makeIntCompactDescrByID('vehicle', nID, vID))
                except: continue

            inv_vehicles = dict((invID, cd) for invID, cd in veh_cds.items())

            t_cache        = {}
            t_in_veh       = {}
            crew_map       = {}
            current_tman_id = 10

            for invID, name in my_garage.items():
                if invID not in veh_cds: continue
                descr      = vehicles.VehicleDescr(compactDescr=veh_cds[invID])
                crew_ids   = []
                nationID   = descr.type.id[0]
                vehTypeID  = descr.type.id[1]

                for role in descr.type.crewRoles:
                    passport = tankmen.generatePassport(nationID)
                    tman_cd  = tankmen.generateCompactDescr(passport, vehTypeID, role[0], 100)
                    t_cache[current_tman_id]  = tman_cd
                    t_in_veh[current_tman_id] = invID
                    crew_ids.append(current_tman_id)
                    current_tman_id += 1
                crew_map[invID] = crew_ids
		
            _modules_inventory = {}
            _modules_by_type   = {}

            for nationID in range(len(nations.NAMES)):
                try:
                    for chassis in vehicles.g_cache.chassis(nationID).values():
                        cd = chassis.get('compactDescr')
                        if cd:
                            _modules_inventory[cd] = 1
                            _modules_by_type.setdefault(_CHASSIS_IDX, {})[cd] = 1

                    for turret in vehicles.g_cache.turrets(nationID).values():
                        cd = turret.get('compactDescr')
                        if cd:
                            _modules_inventory[cd] = 1
                            _modules_by_type.setdefault(_TURRET_IDX, {})[cd] = 1

                    for engine in vehicles.g_cache.engines(nationID).values():
                        cd = engine.get('compactDescr')
                        if cd:
                            _modules_inventory[cd] = 1
                            _modules_by_type.setdefault(_ENGINE_IDX, {})[cd] = 1

                    for gun in vehicles.g_cache.guns(nationID).values():
                        cd = gun.get('compactDescr')
                        if cd:
                            _modules_inventory[cd] = 1
                            _modules_by_type.setdefault(_GUN_IDX, {})[cd] = 1

                    for radio in vehicles.g_cache.radios(nationID).values():
                        cd = radio.get('compactDescr')
                        if cd:
                            _modules_inventory[cd] = 1
                            _modules_by_type.setdefault(_RADIO_IDX, {})[cd] = 1
                    try:
                        for od in vehicles.g_cache.optionalDevices().values():
                            cd = od.get('compactDescr')
                            if cd:
                                _modules_inventory[cd] = 1
                                _modules_by_type.setdefault(_OPTDEV_IDX, {})[cd] = 1
                                all_unlocks.append(cd)
                    except Exception as e:
                        print "[OFFLINE] Error loading optional devices: %s" % e
                    try:
                        for eq in vehicles.g_cache.equipments().values():
                            cd = eq.get('compactDescr')
                            if cd:
                                _modules_inventory[cd] = 1
                                _modules_by_type.setdefault(_EQUIP_IDX, {})[cd] = 1
                                all_unlocks.append(cd)
                    except Exception as e:
                        print "[OFFLINE] Error loading equipment: %s" % e
                except Exception as e:
                    pass
            print "[OFFLINE] Loaded %d modules" % len(_modules_inventory)

            inv_data = [
                inv_vehicles,
                dict((i, {})         for i in my_garage),
                dict((i, [])         for i in my_garage),
                crew_map,
                dict((i, (0, 100))   for i in my_garage),
                dict((i, [0, 0, 0])  for i in my_garage),
                dict((i, [0, 0, 0])  for i in my_garage),
                dict((i, 0)          for i in my_garage),
                dict((i, 0)          for i in my_garage)
            ]

            off_stats = {
                'credits':          100000000,
                'gold':             100000000,
                'freeXP':           100000000,
                'vehTypeXP':        {}, 
                'tkillIsSuspected': False, 
                'restrictions':     0,
                'clanInfo':         None,
                'unlocks':          all_unlocks + list(_modules_inventory.keys()),
                'eliteVehicles':    all_unlocks,
                'rev':              1,
                'slots':            210,
                'berths':           1000,
                'currentVehInvID':  1,
                'isPremium':        True,
                'premiumExpiryTime':1999999999,
                'attrs':            ACCOUNT_ATTR.PREMIUM,
                'dossier': '', 
                'doubleXPVehs': [],
                'multipliedXPVehs':  [],
                'vehTypeLocks':      {},
                'denunciationsLeft':    0,
                'globalVehicleLocks':   {},
                'freeVehiclesLeft':     0,
                'vehicleSellsLeft':     0,
                'freeTMenLeft':         0,
                'hasFinPassword':       False,
                'clanDBID':             0,
            }

            if not BigWorld.player():
                BigWorld.createEntity('Account', spaceID, 0, (0, 0, 0), (0, 0, 0), {'serverSettings': {
                    'voipDomain': '',
                    'file_server': {
                        'clan_emblems':       {'url_template': '', 'cache_life_time': 0},
                        'clan_emblems_small': {'url_template': '', 'cache_life_time': 0},
                    },
                }})
                p = BigWorld.player()
                p.name = 'Commander'
                import Account as _Acct2
                if _Acct2.g_accountRepository is not None:
                    _Acct2.g_accountRepository.fileServerSettings = {
                        'clan_emblems':       {'url_template': '', 'cache_life_time': 0},
                        'clan_emblems_small': {'url_template': '', 'cache_life_time': 0},
                    }

                import Account as _Acct2
                _orig_cfc_get = _Acct2.g_accountRepository.customFilesCache.__class__.get
                def _safe_cfc_get(self_cfc, url, callback):
                    if not url:
                        if callback: BigWorld.callback(0, lambda cb2=callback: cb2(url, None))
                        return
                    return _orig_cfc_get(self_cfc, url, callback)
                import new as _new
                _Acct2.g_accountRepository.customFilesCache.get = _new.instancemethod(
                    _safe_cfc_get,
                    _Acct2.g_accountRepository.customFilesCache,
                    _Acct2.g_accountRepository.customFilesCache.__class__
                )
                
                
                import CurrentVehicle

                class OfflineVehicleWrapper(object):
                    def __init__(self, invID):
                        self.inventoryId  = invID
                        self.descriptor   = vehicles.VehicleDescr(compactDescr=veh_cds[invID])
                        if not hasattr(self.descriptor, 'camouflage'):
                            self.descriptor.camouflage = None
                        if not hasattr(self.descriptor, 'hornID'):
                            self.descriptor.hornID = 0
                        self.level        = self.descriptor.level
                        self.crew         = [(tid, idx) for idx, tid in enumerate(crew_map[invID])]
                        self.health       = 100
                        self.modelState   = 'undamaged'
                        self.lock         = 0
                        self.isElite      = True
                        self.tags         = self.descriptor.type.tags
                        self.shells       = list(_vehicle_shells.get(invID, []))
                        self.equipments   = list(_vehicle_equipments.get(invID, [0, 0, 0]))
                        self.repairCost   = 0
                    def __getattr__(self, n): return None

                def call_smart(cb, data):
                    if not cb: return
                    import inspect
                    try:
                        argspec = inspect.getargspec(cb)
                        count = len(argspec.args)
                        if hasattr(cb, 'im_self'): count -= 1

                        if count == 2: 
                            BigWorld.callback(0, lambda: cb(0, data))
                        elif count == 1: 
                            BigWorld.callback(0, lambda: cb(data))
                        else:
                            BigWorld.callback(0, lambda: cb(0, data, None))
                    except:
                        try: BigWorld.callback(0, lambda: cb(0, data))
                        except: pass

                def makeMock(obj_name, method_name):
                    def force_cb(self, *args, **kwargs):
                        #print "[OFFLINE] makeMock called: obj=%s method=%s" % (obj_name, method_name)
                        cb  = next((a for a in args if callable(a)), kwargs.get('callback'))
                        req = args[0] if len(args) > 0 else None
                        res = 0

                        if method_name in ('get', 'getCache', 'request'):
                            if obj_name == 'stats':
                                _int_keys = set(['credits','gold','freeXP','slots','berths','rev',
                                                 'premiumExpiryTime','attrs','currentVehInvID','restrictions'])
                                res = off_stats.get(req, 0 if req in _int_keys else {} if isinstance(req, str) else 0)
                            else:
                                res = off_stats.get(req, {})
                                
                        elif obj_name == 'shop' and method_name == 'getVehiclesSellPrices':
                            vehList = args[0] if args else []
                            res = [(1000, 0)] * len(vehList)
                        
                        elif obj_name == 'shop' and method_name == 'getSellPriceModifiers':
                            res = (0, 400, 0.5)
                            
                        elif method_name == 'getItems':
                            if obj_name == 'inventory':
                                if req == 1:
                                    res = {
                                        'compDescr': inv_vehicles,
                                        'crew': crew_map,
                                        'shells': dict((invID, list(_vehicle_shells.get(invID, [])))               for invID in my_garage),
                                        'shellsLayout': dict((invID, {}) for invID in my_garage),
                                        'repair': dict((invID, (0, 100)) for invID in my_garage),
                                        'eqs': dict((invID, list(_vehicle_equipments.get(invID, [0, 0, 0])))    for invID in my_garage),
                                        'eqsLayout': dict((invID, list(_vehicle_equipments.get(invID, [0, 0, 0])))    for invID in my_garage),
                                        'settings': dict((invID, 0) for invID in my_garage),
                                        'lock': dict((invID, 0) for invID in my_garage)
                                    }
                                elif req == 8:
                                    res = {'compDescr': t_cache, 'vehicle': t_in_veh}
                                elif req in _modules_by_type:
                                    res = _modules_by_type[req]
                                else:
                                    res = {}
                            elif obj_name == 'shop':
                                nationID = args[1] if len(args) > 1 else None
                                prices   = _build_shop_prices()
                                import nations as _nat
                                from items import ITEM_TYPE_INDICES as _ITI2
                                if req in (_ITI2['optionalDevice'], _ITI2['equipment']):
                                    nation_data = prices.get(_nat.NONE_INDEX, {})
                                else:
                                    nation_data = prices.get(nationID, {})
                                if req in nation_data:
                                    res = nation_data[req]
                                else:
                                    res = ({}, set())
                        elif method_name == 'setCurrentVehicle':
                            invID = args[0] if args else None
                            if invID is not None and invID in veh_cds:
                                import CurrentVehicle
                                CurrentVehicle.g_currentVehicle._CurrentVehicle__vehicle = OfflineVehicleWrapper(invID)
                                off_stats['currentVehInvID'] = invID
                                BigWorld.callback(0.05, CurrentVehicle.g_currentVehicle.onChanged)
                            res = 0
                        elif obj_name == 'shop':
                                if method_name == 'buyTankman':
                                    buy_cb = args[4] if len(args) > 4 else cb
                                    new_inv_id = max(t_cache.keys()) + 1 if t_cache else 100
                                    nationID_arg  = args[0] if len(args) > 0 else 0
                                    vehTypeID_arg = args[1] if len(args) > 1 else 0
                                    role_arg      = args[2] if len(args) > 2 else 'loader'
                                    try:
                                        from items import tankmen as tm_module
                                        passport = tm_module.generatePassport(nationID_arg)
                                        new_cd = tm_module.generateCompactDescr(
                                            passport, vehTypeID_arg, role_arg, 100)
                                        t_cache[new_inv_id] = new_cd
                                        if buy_cb:
                                            _id = new_inv_id
                                            BigWorld.callback(0.01, lambda _i=_id: buy_cb(0, _i, t_cache[_i]))
                                    except Exception as e:
                                        print "[OFFLINE] buyTankman error: %s" % e
                                        if buy_cb: BigWorld.callback(0.01, lambda: buy_cb(-1, 0, ''))
                                    return
                                elif method_name == 'buyVehicle':
                                    nationIdx_bv    = args[0] if len(args) > 0 else 0
                                    innationIdx_bv  = args[1] if len(args) > 1 else 0
                                    recruitCrew_bv  = args[3] if len(args) > 3 else True
                                    buy_cb = args[5] if len(args) > 5 else cb
                                    try:
                                        from items import vehicles as _veh_bv
                                        from items import tankmen as tm_module_bv
                                        descr_bv  = _veh_bv.VehicleDescr(typeID=(nationIdx_bv, innationIdx_bv))
                                        new_cd    = descr_bv.makeCompactDescr()
                                        new_inv_id = (max(veh_cds.keys()) if veh_cds else 0) + 1

                                        veh_cds[new_inv_id]      = new_cd
                                        inv_vehicles[new_inv_id] = new_cd
                                        my_garage[new_inv_id]    = descr_bv.name

                                        crew_ids_bv = []
                                        if recruitCrew_bv:
                                            for role in descr_bv.type.crewRoles:
                                                passport = tm_module_bv.generatePassport(nationIdx_bv)
                                                tman_cd  = tm_module_bv.generateCompactDescr(
                                                    passport, innationIdx_bv, role[0], 100)
                                                new_tman_id = (max(t_cache.keys()) if t_cache else 100) + 1
                                                t_cache[new_tman_id]  = tman_cd
                                                t_in_veh[new_tman_id] = new_inv_id
                                                crew_ids_bv.append(new_tman_id)
                                        crew_map[new_inv_id] = crew_ids_bv

                                        type_cd_short = _veh_bv.makeIntCompactDescrByID('vehicle', nationIdx_bv, innationIdx_bv)
                                        if type_cd_short not in off_stats['unlocks']:
                                            off_stats['unlocks'].append(type_cd_short)

                                        print "[OFFLINE] buyVehicle OK: invID=%d nation=%d id=%d" % (new_inv_id, nationIdx_bv, innationIdx_bv)

                                        if buy_cb:
                                            _bv_id = new_inv_id
                                            BigWorld.callback(0.01, lambda _c=buy_cb, _i=_bv_id: _c(0, _i))

                                        BigWorld.callback(0.05, g_playerEvents.onInventoryResync)
                                    except Exception as e:
                                        print "[OFFLINE] buyVehicle error: %s" % e
                                        traceback.print_exc()
                                        if buy_cb: BigWorld.callback(0.01, lambda _c=buy_cb: _c(-1, 0))
                                    return
                                elif method_name == 'getBerthsPrices':
                                    res = (300, [300, 600, 900])
                                elif method_name == 'getTankmanCost':
                                    res = ({'credits': 0, 'gold': 0}, {'credits': 20000, 'gold': 0}, {'credits': 0, 'gold': 200})
                                elif method_name == 'getSlotsPrices':
                                    res = (300, [300, 600, 900])
                                elif method_name == 'getExchangeRate':
                                    res = (400, 1)
                                elif method_name == 'getFreeXPConversion':
                                    res = (5, 1)
                                elif method_name == 'getPremiumCost':
                                    res = {1: 250, 3: 650, 7: 1200}
                                elif method_name == 'getCamouflageCost':
                                    res = {7: (400, 1), 30: (1200, 1), 0: (3000, 1)}
                                elif method_name == 'getHornCost':
                                    from items import vehicles as _veh_h
                                    try:
                                        _horns = _veh_h.g_cache.horns()
                                        res = dict((hid, 100) for hid in _horns) if _horns else {}
                                    except:
                                        res = {}
                                elif obj_name == 'shop' and method_name == 'getDailyXPFactor':
                                    res = (1, 1)
                                elif method_name == 'getDropSkillCost':
                                    res = {0: {'credits': 10,    'gold': 10,  'xpReuseFraction': 0.5},
                                           1: {'credits': 20000, 'gold': 0,   'xpReuseFraction': 0.5},
                                           2: {'credits': 0,     'gold': 200, 'xpReuseFraction': 0.5}}
                                elif obj_name == 'shop' and method_name == 'getGoldPackets':
                                    res = {}
                                elif obj_name == 'shop' and method_name == 'getAmmoSellPrice':
                                    res = 0
                                
                                elif method_name == 'getPrice':
                                    res = (0, 0)
                                
                                elif obj_name == 'inventory' and method_name == 'equipEquipments':
                                    res = 0
                        elif obj_name == 'inventory' and method_name == 'setAndFillLayouts':
                            vehicleInvID_sfl = args[0] if len(args) > 0 else None
                            shellsLayout_sfl = args[1] if len(args) > 1 else []
                            eqsLayout_sfl    = args[2] if len(args) > 2 else []
                            sfl_cb           = args[3] if len(args) > 3 else cb
                            try:
                                if shellsLayout_sfl and vehicleInvID_sfl in veh_cds:
                                    shells_list = []
                                    layout = list(shellsLayout_sfl)
                                    while len(layout) >= 2:
                                        cd_s = layout.pop(0)
                                        cnt  = layout.pop(0)
                                        if cd_s and cd_s != -1:
                                            shells_list.append(cd_s)
                                            shells_list.append(cnt)
                                    _vehicle_shells[vehicleInvID_sfl] = shells_list
                                if eqsLayout_sfl and vehicleInvID_sfl in veh_cds:
                                    eq_list = []
                                    layout2 = list(eqsLayout_sfl)
                                    while len(layout2) >= 2:
                                        cd_e = layout2.pop(0)
                                        cnt2 = layout2.pop(0)
                                        eq_list.append(cd_e if (cd_e and cd_e != -1) else 0)
                                    while len(eq_list) < 3:
                                        eq_list.append(0)
                                    _vehicle_equipments[vehicleInvID_sfl] = eq_list[:3]
                                from CurrentVehicle import g_currentVehicle as _gcv2
                                veh2 = _gcv2.vehicle
                                if veh2 and getattr(veh2, 'inventoryId', None) == vehicleInvID_sfl:
                                    _shells_raw_sfl = list(_vehicle_shells.get(vehicleInvID_sfl, []))
                                    if hasattr(type(veh2), 'setShellsList'):
                                        try:
                                            veh2.setShellsList(_shells_raw_sfl)
                                        except Exception as _e_ss:
                                            print "[OFFLINE] setShellsList error: %s" % _e_ss
                                    else:
                                        try:
                                            veh2.shells = _shells_raw_sfl
                                        except AttributeError:
                                            pass
                                    try:
                                        veh2.equipments = list(_vehicle_equipments.get(vehicleInvID_sfl, [0, 0, 0]))
                                    except AttributeError:
                                        pass
                                    BigWorld.callback(0.05, _gcv2.onChanged)
                                BigWorld.callback(0.05, g_playerEvents.onInventoryResync)
                                print "[OFFLINE] setAndFillLayouts OK: veh=%s shells=%r eqs=%r" % (
                                    vehicleInvID_sfl,
                                    _vehicle_shells.get(vehicleInvID_sfl),
                                    _vehicle_equipments.get(vehicleInvID_sfl)
                                )
                            except Exception as _e_sfl:
                                print "[OFFLINE] setAndFillLayouts error: %s" % _e_sfl
                            if sfl_cb:
                                BigWorld.callback(0.01, lambda _c=sfl_cb: _c(0, '', {}))
                            return
                        if obj_name == 'shop' and method_name == 'getItems':
                            if cb:
                                _cb = cb
                                _res = res
                                BigWorld.callback(0, lambda cb2=_cb, r=_res: cb2(0, r, 0))
                        else:
                            call_smart(cb, res)
                    return force_cb

                mocked_methods = [
                    'request', 'get', 'getItems', 'getCache',
                    'setCurrentVehicle', 'changeVehicleSetting', 'respecTankman',
                    'buyTankman', 'dropTankmanSkill',
                    'getVehicleSellPrice', 'getComponentSellPrice', 'buyVehicle', 'buy',
                    'sell', 'repair', 'exchange', 'convertToFreeXP', 'upgradeToPremium',
                    'buySlot', 'buyBerths',
                    'getBerthsPrices', 'getTankmanCost', 'getSlotsPrices',
                    'getExchangeRate', 'getFreeXPConversion', 'getPremiumCost',
                    'getSellPriceModifiers', 'getPaidRemovalCost', 'getTradeFees',
                    'getVehiclesSellPrices', 'getPassportChangeCost', 'getPrice',
                    'getBerthsPrices', 'getNextBerthPackPrice',
                    'getCamouflageCost', 'getHornCost',
                    'changeVehicleCamouflage', 'changeVehicleHorn',
                    'getDailyXPFactor', 'getDropSkillCost', 'getGoldPackets',
                    'getAmmoSellPrice', 'equipEquipments',
                    'setAndFillLayouts',
                ]

                for s in ['inventory', 'stats', 'shop', 'dossierCache']:
                    obj = getattr(p, s, None)
                    if obj:
                        for m in mocked_methods:
                            setattr(obj, m, new.instancemethod(makeMock(s, m), obj, obj.__class__))
                        if s == 'shop':
                            def get_next_berth_price(berths, berths_prices):
                                return 300
                            obj.getNextBerthPackPrice = get_next_berth_price
                            def get_next_slot_price(slots_count, slots_prices):
                                return 300
                            obj.getNextSlotPrice = get_next_slot_price
                            
                inv_obj = getattr(p, 'inventory', None)
                if inv_obj:
                    def fake_equip(self, vehicleInvID, itemCompDescr, callback=None):
                        try:
                            from CurrentVehicle import g_currentVehicle
                            veh = g_currentVehicle.vehicle
                            if veh and veh.descriptor:
                                veh.descriptor.installComponent(itemCompDescr)
                                new_cd = veh.descriptor.makeCompactDescr()
                                veh_cds[vehicleInvID]    = new_cd
                                inv_vehicles[vehicleInvID] = new_cd
                                from CurrentVehicle import g_currentVehicle as _gcv
                                BigWorld.callback(0.01, _gcv.onChanged)
                        except Exception as e:
                            print "[OFFLINE] equip error: %s" % e
                        if callback:
                            BigWorld.callback(0.01, lambda cb=callback: call_smart(cb, 0))

                    def fake_addTankmanSkill(self, tmanInvID, skillName, callback=None):
                        try:
                            from items import tankmen as _tm
                            cd = t_cache.get(tmanInvID)
                            if cd:
                                descr = _tm.TankmanDescr(cd)
                                try:
                                    if skillName not in _tm.SKILLS_BY_ROLES.get(descr.role, set()):
                                        if skillName not in _tm.COMMON_SKILLS and skillName != 'brotherhood':
                                            raise ValueError("Wrong skill for role")
                                    if descr.roleLevel < _tm.MAX_SKILL_LEVEL:
                                        descr.roleLevel = _tm.MAX_SKILL_LEVEL
                                    if descr.skills and descr.lastSkillLevel < _tm.MAX_SKILL_LEVEL:
                                        descr.lastSkillLevel = _tm.MAX_SKILL_LEVEL
                                    descr.addSkill(skillName)
                                    t_cache[tmanInvID] = descr.makeCompactDescr()
                                    print "[OFFLINE] addTankmanSkill: tmanID=%d skill=%s OK" % (tmanInvID, skillName)
                                except ValueError as e:
                                    print "[OFFLINE] addTankmanSkill skip: %s" % e
                        except Exception as e:
                            print "[OFFLINE] addTankmanSkill error: %s" % e
                        if callback:
                            BigWorld.callback(0.01, lambda cb=callback: call_smart(cb, 0))

                    inv_obj.addTankmanSkill = new.instancemethod(fake_addTankmanSkill, inv_obj, inv_obj.__class__)
                    
                    def fake_equipTankman(self, vehicleInvID, slotIdx, tmanInvID, callback=None):
                        try:
                            old_crew = list(crew_map.get(vehicleInvID, []))
                            if 0 <= slotIdx < len(old_crew):
                                old_tman = old_crew[slotIdx]
                                if old_tman is not None:
                                    t_in_veh.pop(old_tman, None)
                            if tmanInvID != 0 and tmanInvID in t_cache:
                                old_veh = t_in_veh.get(tmanInvID)
                                if old_veh is not None and old_veh != vehicleInvID:
                                    other_crew = crew_map.get(old_veh, [])
                                    for i2, tid2 in enumerate(other_crew):
                                        if tid2 == tmanInvID:
                                            other_crew[i2] = None
                                t_in_veh[tmanInvID] = vehicleInvID
                                if slotIdx < len(old_crew):
                                    old_crew[slotIdx] = tmanInvID
                                else:
                                    old_crew.append(tmanInvID)
                            elif 0 <= slotIdx < len(old_crew):
                                old_crew[slotIdx] = None
                            crew_map[vehicleInvID] = old_crew
                            from CurrentVehicle import g_currentVehicle
                            veh = g_currentVehicle.vehicle
                            if veh and veh.inventoryId == vehicleInvID:
                                veh.crew = [(tid, idx) for idx, tid in enumerate(old_crew) if tid is not None]
                            print "[OFFLINE] equipTankman: slot=%d tman=%d veh=%d" % (slotIdx, tmanInvID, vehicleInvID)
                        except Exception as e:
                            print "[OFFLINE] equipTankman error: %s" % e
                        if callback:
                            BigWorld.callback(0.01, lambda cb=callback: call_smart(cb, 0))

                    inv_obj.equipTankman = new.instancemethod(fake_equipTankman, inv_obj, inv_obj.__class__)
                    
                    def fake_equipTurret(self, vehicleInvID, itemCompDescr, slotIdx, callback=None):
                        try:
                            from CurrentVehicle import g_currentVehicle
                            veh = g_currentVehicle.vehicle
                            if veh and veh.descriptor:
                                veh.descriptor.installTurret(itemCompDescr, slotIdx)
                                new_cd = veh.descriptor.makeCompactDescr()
                                veh_cds[vehicleInvID]    = new_cd
                                inv_vehicles[vehicleInvID] = new_cd
                                from CurrentVehicle import g_currentVehicle as _gcv
                                BigWorld.callback(0.01, _gcv.onChanged)
                        except Exception as e:
                            print "[OFFLINE] equipTurret error: %s" % e
                        if callback:
                            BigWorld.callback(0.01, lambda cb=callback: call_smart(cb, 0))

                    inv_obj.equip       = new.instancemethod(fake_equip,       inv_obj, inv_obj.__class__)
                    inv_obj.equipTurret = new.instancemethod(fake_equipTurret, inv_obj, inv_obj.__class__)
                    def fake_equipOptionalDevice(self, vehicleInvID, itemCompDescr, slotIdx,isUseGold=False, callback=None):
                        try:
                            from CurrentVehicle import g_currentVehicle
                            veh = g_currentVehicle.vehicle
                            if veh and veh.descriptor:
                                if itemCompDescr == 0:
                                    veh.descriptor.removeOptionalDevice(slotIdx)
                                    print "[OFFLINE] Removed device from slot %d" % slotIdx
                                else:
                                    veh.descriptor.installOptionalDevice(itemCompDescr, slotIdx)
                                    print "[OFFLINE] Equipped device %d in slot %d" % (itemCompDescr, slotIdx)
                                new_cd = veh.descriptor.makeCompactDescr()
                                veh_cds[vehicleInvID] = new_cd
                                inv_vehicles[vehicleInvID] = new_cd
                                from CurrentVehicle import g_currentVehicle as _gcv
                                BigWorld.callback(0.01, _gcv.onChanged)
                        except Exception as e:
                            print "[OFFLINE] equipOptionalDevice error: %s" % e
                        if callback:
                            BigWorld.callback(0.01, lambda cb=callback: call_smart(cb, 0))

                    inv_obj.equipOptionalDevice = new.instancemethod(fake_equipOptionalDevice, inv_obj, inv_obj.__class__)

                    def fake_equipEquipments(self, vehicleInvID, equipments, callback=None):
                        try:
			    _vehicle_equipments[vehicleInvID] = list(equipments)	
                            print "[OFFLINE] Equipping items %r on vehicle %d" % (equipments, vehicleInvID)
                            from CurrentVehicle import g_currentVehicle as _gcv
                            veh = _gcv.vehicle
                            if veh is not None and getattr(veh, 'inventoryId', None) == vehicleInvID:
                                try:
                                    veh.equipments = list(_vehicle_equipments[vehicleInvID])
                                except AttributeError:
                                    pass
                            BigWorld.callback(0.01, _gcv.onChanged)
                            BigWorld.callback(0.01, g_playerEvents.onInventoryResync)
                        except Exception as e:
                            print "[OFFLINE] equipEquipments error: %s" % e
                        if callback: BigWorld.callback(0.01, lambda cb=callback: call_smart(cb, 0))

                    inv_obj.equipEquipments = new.instancemethod(fake_equipEquipments, inv_obj, inv_obj.__class__)

                    p.stats.setEquipments = lambda vehInvId, eqs, cb: cb(0) if cb else None

                    def fake_equipShells(self, vehicleInvID, shells, callback=None):
                        try:
                            _vehicle_shells[vehicleInvID] = list(shells) if shells else []
                            from CurrentVehicle import g_currentVehicle
                            veh = g_currentVehicle.vehicle
                            if veh is not None and getattr(veh, 'inventoryId', None) == vehicleInvID:
                                _shells_raw_es = list(_vehicle_shells[vehicleInvID])
                                if hasattr(type(veh), 'setShellsList'):
                                    try:
                                        veh.setShellsList(_shells_raw_es)
                                    except Exception as _e_ss:
                                        print "[OFFLINE] setShellsList error: %s" % _e_ss
                                else:
                                    try:
                                        veh.shells = _shells_raw_es
                                    except AttributeError:
                                        pass
                                print "[OFFLINE] equipShells OK: invID=%d" % vehicleInvID
                                from CurrentVehicle import g_currentVehicle as _gcv
                                BigWorld.callback(0.01, _gcv.onChanged)
                            BigWorld.callback(0.01, g_playerEvents.onInventoryResync)
                        except Exception as e:
                            print "[OFFLINE] equipShells error: %s" % e
                        if callback:
                            BigWorld.callback(0.01, lambda cb=callback: call_smart(cb, 0))

                    inv_obj.equipShells = new.instancemethod(fake_equipShells, inv_obj, inv_obj.__class__)
                    
                    def fake_changeVehicleCamouflage(self, vehicleInvID, camouflageID, days, callback=None):
                        try:
                            from CurrentVehicle import g_currentVehicle
                            veh = g_currentVehicle.vehicle
                            if veh and veh.descriptor:
                                import time as _time
                                if camouflageID == 0:
                                    veh.descriptor.camouflage = None
                                else:
                                    veh.descriptor.camouflage = (camouflageID, int(_time.time()), days)
                                new_cd = veh.descriptor.makeCompactDescr()
                                veh_cds[vehicleInvID] = new_cd
                                inv_vehicles[vehicleInvID] = new_cd
                                from CurrentVehicle import g_currentVehicle as _gcv
                                BigWorld.callback(0.01, _gcv.onChanged)
                                print "[OFFLINE] changeVehicleCamouflage: camouflageID=%s days=%s" % (camouflageID, days)
                        except Exception as e:
                            print "[OFFLINE] changeVehicleCamouflage error: %s" % e
                        if callback:
                            BigWorld.callback(0.01, lambda cb=callback: call_smart(cb, 0))

                    inv_obj.changeVehicleCamouflage = new.instancemethod(
                        fake_changeVehicleCamouflage, inv_obj, inv_obj.__class__)

                    def fake_changeVehicleHorn(self, vehicleInvID, hornID, callback=None):
                        try:
                            from CurrentVehicle import g_currentVehicle
                            veh = g_currentVehicle.vehicle
                            if veh and veh.descriptor:
                                veh.descriptor.hornID = hornID if hornID else 0
                                new_cd = veh.descriptor.makeCompactDescr()
                                veh_cds[vehicleInvID] = new_cd
                                inv_vehicles[vehicleInvID] = new_cd
                                from CurrentVehicle import g_currentVehicle as _gcv
                                BigWorld.callback(0.01, _gcv.onChanged)
                                print "[OFFLINE] changeVehicleHorn: hornID=%s" % hornID
                        except Exception as e:
                            print "[OFFLINE] changeVehicleHorn error: %s" % e
                        if callback:
                            BigWorld.callback(0.01, lambda cb=callback: call_smart(cb, 0))

                    inv_obj.changeVehicleHorn = new.instancemethod(
                        fake_changeVehicleHorn, inv_obj, inv_obj.__class__)
                    
                    def fake_dismissTankman(self, tmanInvID, callback=None):
                        try:
                            t_cache.pop(tmanInvID, None)
                            t_in_veh.pop(tmanInvID, None)
                            for _vid in list(crew_map.keys()):
                                _c = crew_map[_vid]
                                if tmanInvID in _c:
                                    _c[_c.index(tmanInvID)] = None
                            print "[OFFLINE] dismissTankman: tmanID=%d OK" % tmanInvID
                        except Exception as e:
                            print "[OFFLINE] dismissTankman error: %s" % e
                        if callback: BigWorld.callback(0.01, lambda cb=callback: call_smart(cb, 0))

                    inv_obj.dismissTankman = new.instancemethod(fake_dismissTankman, inv_obj, inv_obj.__class__)

                    def fake_sellVehicle(self, vehicleInvID, *args, **kwargs):
                        _cb = None
                        for _a in list(args) + list(kwargs.values()):
                            if callable(_a): _cb = _a; break
                        try:
                            veh_cds.pop(vehicleInvID, None)
                            inv_vehicles.pop(vehicleInvID, None)
                            my_garage.pop(vehicleInvID, None)
                            crew_map.pop(vehicleInvID, None)
                            print "[OFFLINE] sellVehicle: invID=%d OK" % vehicleInvID
                        except Exception as e:
                            print "[OFFLINE] sellVehicle error: %s" % e
                        if _cb: BigWorld.callback(0.01, lambda cb=_cb: cb(0))

                    inv_obj.sellVehicle = new.instancemethod(fake_sellVehicle, inv_obj, inv_obj.__class__)
                    
                p.selectVehicle = lambda invID: (
                    setattr(CurrentVehicle.g_currentVehicle, '_CurrentVehicle__vehicle', OfflineVehicleWrapper(invID)),
                    CurrentVehicle.g_currentVehicle.onChanged(),
                    None
                )[2]

                p.stats._Stats__cache = off_stats
                p.inventory._Inventory__cache = {
                    'items':        dict((cd, 1) for cd in _modules_inventory.keys()),
                    'compDescr':    inv_vehicles,
                    'vehicles':     { 'invData': inv_data },
                    'tankmen':      t_cache,
                    'potapovQuests': {}
                }

                class FakeS(str):
                    def __getattr__(self, n): return lambda *a, **k: FakeS("")
                    def __getitem__(self, k): return FakeS("")
                AS.AccountSettings._AccountSettings__readUserSection = staticmethod(lambda *a: FakeS(""))

                if 1 in veh_cds:
                    CurrentVehicle.g_currentVehicle._CurrentVehicle__vehicle = OfflineVehicleWrapper(1)

            from gui.WindowsManager import g_windowsManager
            g_windowsManager.showLobby()

            try:
                from gui.Scaleform.Waiting import Waiting
                Waiting.close()
            except: pass

            def refresh_gui():
                g_playerEvents.onStatsResync()
                g_playerEvents.onInventoryResync()
                from gui.WindowsManager import g_windowsManager
                g_windowsManager.showLobby() 

            BigWorld.callback(0.01, refresh_gui)

        except Exception:
            traceback.print_exc()

    connectionManager.connect = fake_connect
    print "[OFFLINE] Ready"
init_offline()
def _apply_surgical_fixes():
    from gui.Scaleform.utils.gui_items import FittingItem
    def safe_level_fget(self):
        try:
            if self.itemTypeName == 'vehicle':
                return self.descriptor.level
            return self.descriptor.get('level', 0)
        except:
            return 0
    FittingItem.level = property(safe_level_fget)
    def safe_name_fget(self):
        try:
            if self.itemTypeName == 'vehicle':
                return self.descriptor.type.userString
            return self.descriptor.get('userString', 'Unknown Item')
        except:
            return "Item %s" % str(getattr(self, 'compactDescr', 'ID'))
    FittingItem.name = property(safe_name_fget)
    def safe_longName_fget(self):
        try:
            from items import ITEM_TYPE_NAMES as _ITN
            if self.itemTypeName == _ITN[1]:
                from gui.Scaleform.utils.gui_items import getVehicleFullName
                return getVehicleFullName(self.descriptor)
            if self.itemTypeName == _ITN[10]:
                import BigWorld as _BW, nations as _nat
                from helpers.i18n import makeString as _ms
                try:
                    n = self.nation
                    if n == _nat.INDICES.get('germany', -1):
                        cal = float(self.descriptor['caliber']) / 10
                        dim = _ms('#item_types:shell/dimension/sm')
                    elif n == _nat.INDICES.get('usa', -1):
                        cal = float(self.descriptor['caliber']) / 25.4
                        dim = _ms('#item_types:shell/dimension/inch')
                    else:
                        cal = self.descriptor['caliber']
                        dim = _ms('#item_types:shell/dimension/mm')
                    return _ms('#item_types:shell/name') % {
                        'kind': _ms('#item_types:shell/kinds/' + self.descriptor.get('kind', '')),
                        'name': self.name,
                        'caliber': _BW.wg_getNiceNumberFormat(cal),
                        'dimension': dim}
                except: pass
            desc = self.descriptor
            ustr = desc.get('userString', desc.get('name', 'Unknown')) if isinstance(desc, dict) else 'Unknown'
            return (self.userType + ' ' + ustr).strip()
        except:
            return 'Unknown'
    FittingItem.longName = property(safe_longName_fget)
    from gui.Scaleform.ToolTipManager import g_instance as _ttm
    if not hasattr(_ttm, '_ToolTipManager__vehicleTypeLock'):
        _ttm._ToolTipManager__vehicleTypeLock = {}
    if not hasattr(_ttm, '_ToolTipManager__globalVehicleLocks'):
        _ttm._ToolTipManager__globalVehicleLocks = {}

    try:
        import gui.Scaleform.utils.gui_items as _gi_mod
        _orig_gdd = _gi_mod.getDictDescr
        def _safe_gdd(cd):
            try:
                desc = _orig_gdd(cd)
                if isinstance(desc, dict) and 'shots' not in desc:
                    desc['shots'] = []
                return desc
            except:
                return {}
        _gi_mod.getDictDescr = _safe_gdd
    except: pass
_apply_surgical_fixes()