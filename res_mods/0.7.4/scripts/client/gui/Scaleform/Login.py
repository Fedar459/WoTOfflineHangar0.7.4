import BigWorld, ResMgr, Settings, MusicController
from account_helpers import pwd_token
from adisp import process
import constants, sys
from ConnectionManager import connectionManager
from debug_utils import LOG_CURRENT_EXCEPTION, LOG_DEBUG, LOG_ERROR
from gui.Scaleform import SCALEFORM_WALLPAPER_PATH
from helpers import i18n
from account_helpers.SteamAccount import g_steamAccount
from helpers.obfuscators import PasswordObfuscator
from helpers.links import openRegistrationWebsite, openMigrationWebsite
from helpers.time_utils import makeLocalServerTime
from gui import VERSION_FILE_PATH, GUI_SETTINGS
from gui.Scaleform.Disconnect import Disconnect
from gui.Scaleform.EULA import EULAInterface
from gui.Scaleform.Waiting import Waiting
from constants import IS_DEVELOPMENT
from external_strings_utils import isAccountLoginValid, isPasswordValid, _LOGIN_NAME_MIN_LENGTH, isAccountNameValid
from gui.Scaleform.windows import UIInterface
import random, json
from PlayerEvents import g_playerEvents
from predefined_hosts import g_preDefinedHosts, AUTO_LOGIN_QUERY_URL, AUTO_LOGIN_QUERY_TIMEOUT
import Offline.Manager as OfflineManager
OfflineManager.init_offline()

class Login(UIInterface):
    IS_FIRST_RUN = True
    __APPLICATION_CLOSE_DELAY_DEFAULT = 15

    def __init__(self):
        self.__user = ''
        self.__host = ''
        self.__pass = ''
        self.__rememberPwd = False
        self.__closeCallbackId = None
        self.__eula = EULAInterface()
        self.__loginQueue = False
        self.__kickedFromServer = False
        self.__capsLockState = None
        self.__showLoginWallpaperNode = 'showLoginWallpaper'
        UIInterface.__init__(self)
        return

    def populateUI(self, proxy):
        UIInterface.populateUI(self, proxy)
        self.uiHolder.movie.backgroundAlpha = 1.0
        self.uiHolder.addExternalCallbacks({'login.Login': self.onLogin,
         'login.Register': self.onRegister,
         'login.SetRememberPassword': self.onSetRememberPassword,
         'login.ExitFromAutoLogin': self.onExitFromAutoLogin,
         'login.EULAClose': self.steamLogin,
         'login.ConfirmUpdate': self.doUpdate,
         'login.tryCreateAnAccount': self.onTryCreateAnAccount})
        self.__loadUserConfig()
        g_preDefinedHosts.readScriptConfig(Settings.g_instance.scriptConfig)
        connectionManager.connectionStatusCallbacks += self.__handleConnectionStatus
        connectionManager.onConnected += self.__onConnected
        connectionManager.searchServersCallbacks += self.__serversFind
        connectionManager.startSearchServers()
        connectionManager.onDisconnected -= Disconnect.show
        Disconnect.hide()
        self.setOptions(g_preDefinedHosts.shortList())
        self.__loadVersion()
        g_playerEvents.onLoginQueueNumberReceived += self.onQueue
        g_playerEvents.onAccountBecomePlayer += self.__pe_onAccountBecomePlayer
        g_playerEvents.onKickWhileLoginReceived += self.handleKickWhileLogin
        Waiting.hide('loadPage')
        Waiting.close()
        MusicController.g_musicController.stopAmbient()
        try:
            MusicController.g_musicController.play(MusicController.MUSIC_EVENT_LOGIN)
        except AttributeError:
            pass
        self.__eula.populateUI(proxy)
        self.uiHolder.call('login.ShowLicense', [self.__eula.isShowLicense()])
        self.uiHolder.call('login.isSteam', [g_steamAccount.isValid])
        if not self.__eula.isShowLicense():
            self.steamLogin()
        self.__loadRandomBgImage()
        if constants.IS_DEVELOPMENT:
            try:
                tmp_fil = open('GUIUnitTest.ut', 'r')
                if tmp_fil.readline().strip() != '':
                    tmp_fil.close()
                    sys.path.append('../../gui_unit_test/scripts')
                    import GUIUnitTest
                else:
                    tmp_fil.close()
            except IOError:
                pass

        self.__capsLockCallback = BigWorld.callback(0.1, self.__checkCapsLockState)

    def dispossessUI(self):
        if self.__capsLockCallback is not None:
            BigWorld.cancelCallback(self.__capsLockCallback)
            self.__capsLockCallback = None
        connectionManager.connectionStatusCallbacks -= self.__handleConnectionStatus
        connectionManager.onConnected -= self.__onConnected
        connectionManager.stopSearchServers()
        connectionManager.searchServersCallbacks -= self.__serversFind
        connectionManager.onDisconnected += Disconnect.show
        g_playerEvents.onLoginQueueNumberReceived -= self.onQueue
        g_playerEvents.onAccountBecomePlayer -= self.__pe_onAccountBecomePlayer
        g_playerEvents.onKickWhileLoginReceived -= self.handleKickWhileLogin
        self.uiHolder.removeExternalCallbacks('login.Login', 'login.Register', 'login.SetRememberPassword', 'login.ExitFromAutoLogin', 'login.EULAClose', 'login.ConfirmUpdate', 'login.tryCreateAnAccount')
        self.__eula.dispossessUI()
        UIInterface.dispossessUI(self)
        return

    def __loadVersion(self):
        sec = ResMgr.openSection(VERSION_FILE_PATH)
        version = i18n.makeString(sec.readString('appname')) + ' ' + sec.readString('version')
        self.call('Login.SetVersion', [version])

    def __loadUserConfig(self):
        ds = Settings.g_instance.userPrefs[Settings.KEY_LOGIN_INFO]
        isRememberPwd = GUI_SETTINGS.rememberPassVisible
        password = ''
        if ds:
            if GUI_SETTINGS.clearLoginValue:
                ds.writeString('user', '')
                ds.writeString('login', '')
            self.__user = self.__getUserLoginName(ds)
            self.__host = ds.readString('host')
            decrypt = getattr(BigWorld, 'wg_ucpdata', None)
            if 'password' in ds.keys():
                password = ds.readString('password')
                decrypt = PasswordObfuscator().unobfuscate
            else:
                password = ds.readString('pwd')
            if not isRememberPwd:
                self.__rememberPwd = False
                password = ''
            elif len(password) > 0 and 'rememberPwd' not in ds.keys():
                self.__rememberPwd = True
            else:
                self.__rememberPwd = ds.readBool('rememberPwd', False)
            if self.__rememberPwd and decrypt is not None:
                try:
                    password = decrypt(password)
                except (TypeError, AttributeError):
                    LOG_CURRENT_EXCEPTION()

        self.call('login.setDefaultValues', [self.__user,
         password,
         self.__rememberPwd,
         isRememberPwd])
        return

    def __getUserLoginName(self, loginInfoSection):
        userLogin = ''
        if 'user' in loginInfoSection.keys():
            userLogin = loginInfoSection.readString('user', '')
        elif 'login' in loginInfoSection.keys():
            userLogin = BigWorld.wg_ucpdata(loginInfoSection.readString('login', ''))
        return userLogin

    def __saveUserConfig(self, user, password, rememberPwd, host):
        up = Settings.g_instance.userPrefs
        if up.has_key(Settings.KEY_LOGIN_INFO):
            li = up[Settings.KEY_LOGIN_INFO]
        else:
            li = up.write(Settings.KEY_LOGIN_INFO, '')
        if not g_steamAccount.isValid:
            li.writeString('login', BigWorld.wg_cpdata(user) if not GUI_SETTINGS.clearLoginValue else '')
            if 'user' in li.keys():
                li.deleteSection('user')
            li.writeBool('rememberPwd', rememberPwd if GUI_SETTINGS.rememberPassVisible else False)
            if 'password' in li.keys():
                li.deleteSection('password')
            if rememberPwd and GUI_SETTINGS.rememberPassVisible:
                try:
                    li.writeString('pwd', BigWorld.wg_cpdata(password))
                except (TypeError, AttributeError):
                    LOG_CURRENT_EXCEPTION()

            else:
                li.writeString('pwd', '')
        li.writeString('host', host)
        Settings.g_instance.save()

    def showCreateAnAccountDialog(self):
        self.call('login.ShowCreateAnAccount', ['#dialogs:createAnAccount/title', '#dialogs:createAnAccount/message', '#dialogs:createAnAccount/submit'])

    def __createAnAccountResponse(self, succcess, errorMsg):
        self.call('login.CreateAnAccountResponce', [succcess, errorMsg])

    def onTryCreateAnAccount(self, cid, nickname):
        LOG_DEBUG('CREATE ACCOUNT: %s' % str(nickname))
        if len(nickname) < _LOGIN_NAME_MIN_LENGTH:
            return self.__createAnAccountResponse(False, i18n.makeString('#menu:login/status/invalid_login_length') % {'count': _LOGIN_NAME_MIN_LENGTH})
        elif not isAccountNameValid(nickname):
            return self.__createAnAccountResponse(False, '#menu:login/status/invalid_nickname')
        else:
            host = g_preDefinedHosts.byUrl(self.__host)
            password = password = pwd_token.generate(self.__pass)
            urls = host.urlIterator
            if urls is not None:
                if urls.end():
                    urls.cursor = 0
                host = urls.next()
                LOG_DEBUG('Gets next LoginApp url:', host)
            LOG_DEBUG('Try create an account: url=%s; login=%s; password=%s; nickName=%s' % (host.url,
             self.__user,
             password,
             nickname))
            connectionManager.connect(host.url, self.__user, password, host.keyPath, nickname)
            return

    def __checkCapsLockState(self):
        if self.__capsLockState != BigWorld.wg_isCapsLockOn():
            self.__capsLockState = BigWorld.wg_isCapsLockOn()
            self.__setCapsLockState(self.__capsLockState)
        self.__capsLockCallback = BigWorld.callback(0.1, self.__checkCapsLockState)

    def __setCapsLockState(self, isActive):
        self.call('login.setCapsLockState', [isActive])

    def __serversFind(self, servers=None):
        list = g_preDefinedHosts.shortList()
        if servers is not None:
            for name, key in servers:
                if not g_preDefinedHosts.predefined(key):
                    list.append((key, name))

        self.setOptions(list)
        return

    def __handleConnectionStatus(self, stage, status, serverMsg, isAutoRegister):
        if stage == 1 and status != 'LOGGED_ON':
            handlerFunc = None
            if isAutoRegister:
                handlerFunc = self.__logAutoRegisterHandlers.get(status, self.__logOnFailedDefaultHandler)
            else:
                handlerFunc = self.__logOnFailedHandlers.get(status, self.__logOnFailedDefaultHandler)
                if status != 'LOGIN_REJECTED_LOGIN_QUEUE':
                    self.__clearAutoLoginTimer()
                if status != 'LOGIN_REJECTED_RATE_LIMITED':
                    self.__resetLgTimeout()
                self.cancelQueue(showWaiting=False)
                g_preDefinedHosts.clearPeripheryTL()
            try:
                getattr(self, handlerFunc)(status, serverMsg)
            except:
                LOG_ERROR('Handle logon status error: status = %r, message = %r' % (status, serverMsg))
                LOG_CURRENT_EXCEPTION()
                Waiting.hide('login')

            if connectionManager.isUpdateClientSoftwareNeeded():
                self.__handleUpdateClientSoftwareNeeded()
            else:
                connectionManager.disconnect()
        elif stage == 6:
            if not self.__kickedFromServer:
                self.cancelQueue(showWaiting=False)
            self.__setStatus(i18n.convert(i18n.makeString('#menu:login/status/disconnected')))
            connectionManager.disconnect()
        return

    def __onConnected(self):
        g_preDefinedHosts.resetQueryResult()
        self.__loginQueue = False
        LOG_DEBUG('onConnected')

        def iCallback():
            BigWorld.disconnect()
            BigWorld.clearEntitiesAndSpaces()
            from gui.WindowsManager import g_windowsManager
            g_windowsManager.showLogin()
            Waiting.close()

        Waiting.show('enter', interruptCallback=iCallback)

    def __handleUpdateClientSoftwareNeeded(self):
        self.call('login.updateNeeded', [])

    def doUpdate(self, _):
        if not BigWorld.wg_quitAndStartLauncher():
            self.__setStatus(i18n.convert(i18n.makeString('#menu:login/status/launchernotfound')))

    def __handleMigrationNeeded(self):
        if not IS_DEVELOPMENT:
            self.__closeCallbackId = BigWorld.callback(self.__getApplicationCloseDelay(), BigWorld.quit)
            try:
                openMigrationWebsite(self.__user)
            except Exception:
                LOG_CURRENT_EXCEPTION()

    def __getApplicationCloseDelay(self):
        prefs = Settings.g_instance.userPrefs
        if prefs is None:
            delay = Login.__APPLICATION_CLOSE_DELAY_DEFAULT
        else:
            if not prefs.has_key(Settings.APPLICATION_CLOSE_DELAY):
                prefs.writeInt(Settings.APPLICATION_CLOSE_DELAY, Login.__APPLICATION_CLOSE_DELAY_DEFAULT)
            delay = prefs.readInt(Settings.APPLICATION_CLOSE_DELAY)
        return delay

    def setOptions(self, optionsList):
        options = [0]
        options.append('W.o.T. Offline server')
        options.append('localhost:2001')
        for i, (key, name) in enumerate(optionsList):
            if key == self.__host:
                options[0] = i
            options.append(name)
            options.append(key)

        self.call('login.setServersList', options)

    def __setStatus(self, status):
        self.call('login.setErrorMessage', [status])
        Waiting.close()

    __isAutoLoginTimerSet = False
    __isAutoLoginShow = False
    __autoLoginTimerID = None

    def __setAutoLoginTimer(self, time):
        if self.__isAutoLoginTimerSet:
            return
        self.__isAutoLoginTimerSet = True
        LOG_DEBUG('__setAutoLoginTimer', time)
        self.__isAutoLoginShow = True
        if time > 0:
            self.__autoLoginTimerID = BigWorld.callback(time, self.__doAutoLogin)
        else:
            self.__doAutoLogin()

    def __clearAutoLoginTimer(self, clearInFlash=True):
        if self.__isAutoLoginTimerSet:
            LOG_DEBUG('__clearAutoLoginTimer')
            if self.__autoLoginTimerID is not None:
                BigWorld.cancelCallback(self.__autoLoginTimerID)
                self.__autoLoginTimerID = None
            self.__isAutoLoginTimerSet = False
        if self.__isAutoLoginShow:
            urls = g_preDefinedHosts.urlIterator(self.__host)
            if urls is not None:
                urls.resume()
            self.__minOrderInQueue = 18446744073709551615L
            if clearInFlash:
                self.call('login.clearAutoLogin')
            self.__isAutoLoginShow = False
        return

    def __doAutoLogin(self):
        LOG_DEBUG('__doAutoLogin')
        self.__isAutoLoginTimerSet = False
        self.__autoLoginTimerID = None
        self.call('login.doAutoLogin', [])
        return

    def onExitFromAutoLogin(self, *args):
        self.__clearAutoLoginTimer(clearInFlash=False)
        self.__resetLgTimeout()
        g_preDefinedHosts.resetQueryResult()

    __lg_Timeout = 0
    __lg_maxTimeout = 20
    __lg_increment = 5

    def __getLgNextTimeout(self):
        self.__lg_Timeout = min(self.__lg_maxTimeout, self.__lg_Timeout + self.__lg_increment)
        return self.__lg_Timeout

    def __resetLgTimeout(self):
        self.__lg_Timeout = 0

    __logOnFailedHandlers = {'LOGIN_REJECTED_BAN': 'handleLoginRejectedBan',
     'LOGIN_CUSTOM_DEFINED_ERROR': 'handleLoginRejectedBan',
     'LOGIN_REJECTED_RATE_LIMITED': 'handleLoginRejectedRateLimited',
     'LOGIN_REJECTED_USERS_LIMIT': 'handleLoginRejectedUsersLimited',
     'LOGIN_REJECTED_LOGINS_NOT_ALLOWED': 'handleLoginAppFailed',
     'LOGIN_REJECTED_BASEAPP_TIMEOUT': 'handleLoginAppFailed',
     'CONNECTION_FAILED': 'handleLoginAppFailed',
     'DNS_LOOKUP_FAILED': 'handleLoginAppFailed',
     'LOGIN_REJECTED_NOT_REGISTERED': 'handleNotRegistered',
     'LOGIN_REJECTED_ACTIVATING': 'handleActivating'}
    __logAutoRegisterHandlers = {'LOGIN_REJECTED_INVALID_PASSWORD': 'handleAutoRegisterInvalidPass',
     'LOGIN_REJECTED_UNABLE_TO_PARSE_JSON': 'handleAutoRegisterJSONParsingFailed',
     'LOGIN_REJECTED_ACTIVATING': 'handleAutoRegisterActivating'}
    __logOnFailedDefaultHandler = 'handleLogOnFailed'
    __minOrderInQueue = 18446744073709551615L

    def handleLogOnFailed(self, status, _):
        errorMessage = i18n.makeString('#menu:login/status/' + status)
        self.__setStatus(errorMessage)

    def handleAutoRegisterInvalidPass(self, status, message):
        self.__createAnAccountResponse(False, '#menu:login/status/LOGIN_REJECTED_NICKNAME_ALREADY_EXIST')
        Waiting.close()

    def handleAutoRegisterJSONParsingFailed(self, status, message):
        self.__createAnAccountResponse(False, '#menu:login/status/LOGIN_REJECTED_UNABLE_TO_PARSE_JSON')
        Waiting.close()

    def handleActivating(self, status, message):
        message = i18n.makeString('#waiting:message/auto_login_activating')
        self.call('login.setAutoLogin', ['#waiting:titles/registering', message, '#waiting:buttons/exit'])
        self.__setAutoLoginTimer(self.__getLgNextTimeout())

    def handleAutoRegisterActivating(self, status, message):
        self.__createAnAccountResponse(True, '')
        Waiting.hide('login')
        self.handleActivating(status, message)

    def handleNotRegistered(self, status, message):
        if constants.IS_VIETNAM:
            self.showCreateAnAccountDialog()
        Waiting.close()

    def handleLoginRejectedBan(self, status, message):
        try:
            msg_dict = json.loads(message)
        except Exception:
            self.handleLoginCustomDefinedError(status, message)
            return

        if isinstance(msg_dict, dict):
            expiryTime = int(msg_dict.get('expiryTime', 0))
            reason = msg_dict.get('reason', '').encode('utf-8')
        else:
            self.handleLoginCustomDefinedError(status, message)
            return
        if reason == '#ban_reason:china_migration':
            self.__handleMigrationNeeded()
        if reason.startswith('#'):
            reason = i18n.makeString(reason)
        if expiryTime > 0:
            expiryTime = makeLocalServerTime(expiryTime)
            expiryTime = BigWorld.wg_getLongDateFormat(expiryTime) + ' ' + BigWorld.wg_getLongTimeFormat(expiryTime)
            errorMessage = i18n.makeString('#menu:login/status/LOGIN_REJECTED_BAN', time=expiryTime, reason=reason)
        else:
            errorMessage = i18n.makeString('#menu:login/status/LOGIN_REJECTED_BAN_UNLIMITED', reason=reason)
        self.__setStatus(errorMessage)

    def onQueue(self, queueNumber):
        if not self.__loginQueue:
            Waiting.hide('enter')
            self.__loginQueue = True
        message = i18n.makeString('#waiting:message/queue', connectionManager.serverUserName, BigWorld.wg_getIntegralFormat(queueNumber))
        self.call('login.setLoginQueue', ['#waiting:titles/queue', message, '#waiting:buttons/exitQueue'])

    def cancelQueue(self, showWaiting=True, logged=False):
        if self.__loginQueue:
            if showWaiting:
                Waiting.show('enter')
            self.__loginQueue = False
        self.call('login.cancelLoginQueue', [logged])

    def __pe_onAccountBecomePlayer(self):
        self.cancelQueue(logged=True)

    def handleLoginCustomDefinedError(self, _, message):
        errorMessage = i18n.makeString('#menu:login/status/LOGIN_CUSTOM_DEFINED_ERROR', message)
        self.__setStatus(errorMessage)

    def handleLoginRejectedRateLimited(self, status, message):
        errorMessage = i18n.makeString('#menu:login/status/LOGIN_REJECTED_RATE_LIMITED')
        self.__setStatus(errorMessage)
        urls = g_preDefinedHosts.urlIterator(self.__host)
        if urls is not None and urls.end():
            urls.cursor = 0
        message = i18n.makeString('#waiting:message/autoLogin', connectionManager.serverUserName)
        self.call('login.setAutoLogin', ['#waiting:titles/queue', message, '#waiting:buttons/exitQueue'])
        self.__setAutoLoginTimer(self.__getLgNextTimeout())
        return

    def handleKickWhileLogin(self, peripheryID):
        self.__kickedFromServer = True
        messageType = 'another_periphery' if peripheryID else 'checkout_error'
        errorMessage = i18n.makeString('#system_messages:%s' % messageType)
        self.__setStatus(errorMessage)
        urls = g_preDefinedHosts.urlIterator(self.__host)
        if urls is not None and urls.end():
            urls.cursor = 0
        message = i18n.makeString('#waiting:message/%s' % messageType, connectionManager.serverUserName)
        self.call('login.setAutoLogin', ['#waiting:titles/%s' % messageType, message, '#waiting:buttons/cease'])
        self.__setAutoLoginTimer(self.__getLgNextTimeout())
        return

    def handleLoginRejectedUsersLimited(self, status, message):
        errorMessage = i18n.makeString('#menu:login/status/LOGIN_REJECTED_USERS_LIMIT')
        self.__setStatus(errorMessage)

    def __loginToNextLoginApp(self):
        urls = g_preDefinedHosts.urlIterator(self.__host)
        result = False
        if urls is not None:
            result = not urls.end()
            if result:
                Waiting.hide('login')
                self.__setAutoLoginTimer(0)
            else:
                urls.cursor = 0
        return result

    def handleLoginAppFailed(self, status, message):
        if self.handleAutoLoginQueryFailed(status):
            return
        if not self.__loginToNextLoginApp():
            self.handleLogOnFailed(status, message)

    def handleAutoLoginQueryFailed(self, status):
        result = False
        if AUTO_LOGIN_QUERY_URL == self.__host:
            result = True
            Waiting.hide('login')
            self.call('login.setAutoLogin', ['#waiting:titles/auto_login_query_failed', i18n.makeString('#waiting:message/auto_login_query_failed', server=connectionManager.serverUserName, reason=i18n.makeString('#menu:login/status/{0:>s}'.format(status))), '#waiting:buttons/cease'])
            self.__setAutoLoginTimer(AUTO_LOGIN_QUERY_TIMEOUT)
        return result

    def steamLogin(self, callbackId=None):
        if Login.IS_FIRST_RUN and g_steamAccount.isValid:
            Login.IS_FIRST_RUN = False
            self.__loadUserConfig()
            host = self.__host
            if not g_preDefinedHosts.predefined(host):
                host = g_preDefinedHosts.first().url
            self.onLogin(0, '', '', host)

    def __loadRandomBgImage(self):
        wallpapperSettings = self.__readUserPreferenceLogin()
        wallpaperFiles = self.__getWallpapersList()
        BG_IMAGES_PATH = '../maps/login/%s.png'
        if wallpapperSettings['show'] and len(wallpaperFiles) > 0:
            if len(wallpaperFiles) == 1:
                newfile = wallpaperFiles[0]
            else:
                newfile = ''
                while 1:
                    newfile = True and random.choice(wallpaperFiles)
                    if newfile != wallpapperSettings['filename']:
                        break

            self.__saveUserPreferencesLogin(newfile)
            bgImage = BG_IMAGES_PATH % newfile
        else:
            bgImage = BG_IMAGES_PATH % '__login_bg'
            wallpapperSettings['show'] = False
        self.uiHolder.call('login.showWallpaper', [wallpapperSettings['show'], bgImage])

    def __getWallpapersList(self):
        result = []
        ds = ResMgr.openSection(SCALEFORM_WALLPAPER_PATH)
        for filename in ds.keys():
            if filename[-4:] == '.png' and filename[0:2] != '__':
                result.append(filename[0:-4])

        return result

    def __readUserPreferenceLogin(self):
        result = {'show': True,
         'filename': ''}
        userPrefs = Settings.g_instance.userPrefs
        ds = None
        if not userPrefs.has_key(Settings.KEY_LOGINPAGE_PREFERENCES):
            userPrefs.write(Settings.KEY_LOGINPAGE_PREFERENCES, '')
            self.__saveUserPreferencesLogin(result['filename'])
        else:
            ds = userPrefs[Settings.KEY_LOGINPAGE_PREFERENCES]
            result['filename'] = ds.readString('lastLoginBgImage', '')
        if ds is None:
            ds = userPrefs[Settings.KEY_LOGINPAGE_PREFERENCES]
        if not ds.has_key(self.__showLoginWallpaperNode):
            self.__createNodeShowWallpaper()
        result['show'] = ds.readBool(self.__showLoginWallpaperNode, True)
        return result

    def __saveUserPreferencesLogin(self, filename):
        ds = Settings.g_instance.userPrefs[Settings.KEY_LOGINPAGE_PREFERENCES]
        ds.writeString('lastLoginBgImage', filename)

    def __createNodeShowWallpaper(self):
        ds = Settings.g_instance.userPrefs[Settings.KEY_LOGINPAGE_PREFERENCES]
        ds.writeBool(self.__showLoginWallpaperNode, True)

    def onLogin(self, _, user, password, host):
        self.__kickedFromServer = False
        if self.__closeCallbackId:
            BigWorld.cancelCallback(self.__closeCallbackId)
            self.__closeCallbackId = None
        if host == 'localhost:2001':
            self.__host = host
            self.__user = user.lower().strip() if user else 'offline'
            self.__pass = password
            self.__saveUserConfig(self.__user, self.__pass, self.__rememberPwd, self.__host)
            connectionManager.connect(self.__host, self.__user, self.__pass, None)
            return
        if g_steamAccount.isValid:
            user, password = g_steamAccount.getCredentials()
        else:
            user = user.lower().strip()
            if len(user) < _LOGIN_NAME_MIN_LENGTH:
                self.__setStatus(i18n.makeString('#menu:login/status/invalid_login_length') % {'count': _LOGIN_NAME_MIN_LENGTH})
                return
            if not isAccountLoginValid(user) and not IS_DEVELOPMENT:
                self.__setStatus(i18n.makeString('#menu:login/status/invalid_login'))
                return
            password = password.strip()
            if not isPasswordValid(password) and not IS_DEVELOPMENT:
                self.__setStatus(i18n.makeString('#menu:login/status/invalid_password'))
                return
        Waiting.show('login')
        self.__host = host
        self.__user = user
        if constants.IS_VIETNAM:
            self.__pass = password
        self.__saveUserConfig(user, password, self.__rememberPwd, self.__host)
        password = pwd_token.generate(password)
        if AUTO_LOGIN_QUERY_URL == host:
            g_preDefinedHosts.autoLoginQuery(lambda host: connectionManager.connect(host.url, user, password, host.keyPath))
            return
        else:
            host = g_preDefinedHosts.byUrl(host)
            urls = host.urlIterator
            if urls is not None:
                if urls.end():
                    urls.cursor = 0
                host = urls.next()
                LOG_DEBUG('Gets next LoginApp url:', host)
            connectionManager.connect(host.url, user, password, host.keyPath)
            return

    def onRegister(self, _):
        openRegistrationWebsite()

    def onSetRememberPassword(self, _, remember):
        self.__rememberPwd = bool(remember)