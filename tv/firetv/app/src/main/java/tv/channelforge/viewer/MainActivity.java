package tv.channelforge.viewer;

import android.animation.Animator;
import android.animation.AnimatorListenerAdapter;
import android.animation.ValueAnimator;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.ActivityNotFoundException;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Typeface;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.media.SoundPool;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.Settings;
import android.text.SpannableString;
import android.text.TextUtils;
import android.text.style.ForegroundColorSpan;
import android.util.LruCache;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.*;
import androidx.media3.common.AudioAttributes;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.Tracks;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.datasource.DefaultHttpDataSource;
import androidx.media3.datasource.HttpDataSource;
import androidx.media3.exoplayer.DefaultLoadControl;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory;
import androidx.media3.exoplayer.source.LoadEventInfo;
import androidx.media3.exoplayer.source.MediaLoadData;
import androidx.media3.exoplayer.upstream.DefaultBandwidthMeter;
import androidx.media3.ui.PlayerView;
import androidx.media3.ui.AspectRatioFrameLayout;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.text.Normalizer;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.FutureTask;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

@UnstableApi
public class MainActivity extends Activity {
    private String viewerLease;
    private SoundPool menuSounds;
    private int menuTick;
    private boolean menuSoundReady;
    private long lastMenuSound;
    private final List<Creator> creators = new ArrayList<>();
    private final List<Channel> channels = new ArrayList<>();
    private final List<VaultItem> vaultItems = new ArrayList<>();
    private String movieDecade = "all", movieSearch = "", movieGenre = "", movieRating = "";
    private boolean movieKidsOnly = false;
    private JSONArray movieGenres = new JSONArray(), movieRatings = new JSONArray();
    private PlayerView video;
    private FrameLayout activityRoot;
    private View cassetteMotion;
    private Runnable revealMovie;
    private ValueAnimator cassetteAnimator;
    private boolean ejectingTape;
    private LinearLayout movieDetails;
    private TextView insertMovie;
    private TextView touchGuideButton;
    private boolean compactTouchLayout, touchDevice, phoneLayout, phonePortrait, tvTheme;
    private View phoneMenuShade, phoneContent, phoneHeader, phoneHeaderLine;
    private ExoPlayer player;
    private boolean renderedFrame;
    private enum Page { HOME, LIVE, CINEMA, CONTINUE, FAVORITES, SYSTEM }
    private Page activePage = Page.HOME;
    private Page renderedAuxiliary;
    private final Map<Page, TextView> navButtons = new EnumMap<>(Page.class);
    private LinearLayout guide, channelRail, navigationRail, menuPanel, auxiliaryPage;
    private boolean menuCollapsed;
    private int navigationWidth;

    private TextView status, banner, updateButton;
    private LinearLayout bufferPanel, bannerPanel;
    private LinearLayout liveControls;
    private final Runnable hideIdleLiveControls = () -> {
        if (!liveControlsVisible()) return;
        if (!hasWindowFocus()) armLiveControlsHide();
        else hideLiveControls();
    };
    private TextView liveControlChannel, liveControlProgram, liveControlNext, liveControlQuality;
    private ProgressBar liveControlProgress;
    private final Runnable liveControlClock = new Runnable() {
        @Override public void run() {
            if (!liveControlsVisible() || tunedChannel == null) return;
            refreshLiveControls();
            liveControls.postDelayed(this, 2000);
        }
    };
    private ProgressBar bufferSpinner;
    private TextView bufferLabel;
    private TextView touchRetry, touchDebugger;
    private String streamTitle = "";
    private int channelIndex = 0;
    private boolean guideVisible = true;
    private Channel tunedChannel;
    private int liveRetries;
    private long tunedProgramEnd;
    private long transitionAt;
    private String transitionTitle = "";
    private boolean hasUpcomingProgram, upcomingDue, upcomingShown;
    private final Runnable upcomingProgram = () -> { upcomingDue = true; showUpcomingIfPlaying(); };
    private final Runnable liveProgramBoundary = () -> {
        if (tunedChannel == null || guideVisible) return;
        if (tunedChannel.continuousUrl.isEmpty()) {
            retuneAtBoundary();
        } else {
            trackLiveProgram();
            if (!hasUpcomingProgram) refreshOnAirGuide(tunedChannel);
            showChannelBanner(tunedChannel);
        }
    };
    private boolean playbackWaiting, playbackFailed, consumingRetryKey;
    private int temporaryBitrateCap = Integer.MAX_VALUE, rebufferCount;
    private enum PlaybackQuality {
        // Older Studios advertise their 720p track at 4 Mbps. Studio caps its own output.
        HQ("HQ", "up to 720p", 1280, 720, 4_000_000),
        BALANCED("Balanced", "up to 480p / 1 Mbps", 854, 480, 1_000_000),
        DATA_SAVER("Data Saver", "up to 270p / 0.4 Mbps", 480, 270, 400_000);

        final String label, description;
        final int width, height, bitrate;

        PlaybackQuality(String label, String description, int width, int height, int bitrate) {
            this.label = label;
            this.description = description;
            this.width = width;
            this.height = height;
            this.bitrate = bitrate;
        }

        static PlaybackQuality fromSavedBitrate(int bitrate) {
            for (PlaybackQuality quality : values()) if (quality.bitrate == bitrate) return quality;
            return HQ;
        }
    }
    private PlaybackQuality viewerQuality = PlaybackQuality.HQ;
    private long rebufferStarted, totalRebufferMs;
    private final ArrayDeque<Long> recentLiveStalls = new ArrayDeque<>();
    private boolean recovering;
    private boolean usingPreferredRelay, skipPreferredRelay;
    private final Runnable lowerQuality = this::lowerQualityDuringStall;
    private final Runnable resetPlaybackRetries = () -> {
        liveRetries = 0;
        movieRetries = 0;
        setBitrateCap(Integer.MAX_VALUE);
    };
    private VaultItem activeMovie;
    private String movieActivityUrl = "";
    private String liveDepartureUrl = "";
    private long movieActivityAt;
    private boolean movieFinished;
    private int movieRetries, playGeneration;
    private long resumePosition, lastFrameChange, firstFrameMs = -1, tuneStarted;
    private int lastFrameCount = -1, lastErrorCode, lastHttpCode, totalRetries;
    private int segmentLoads, segmentErrors, manifestErrors;
    private long segmentLoadMs, segmentLoadBytes, slowestSegmentMs, slowestManifestMs;
    private int relayCacheHits, relayCacheMisses;
    private long slowestRelayUpstreamMs = -1, slowestStudioResponseMs = -1;
    private String deliveryPath = "unknown";
    private JSONObject lastPublicPlayback;
    private String lastReason = "none", decoderName = "unknown", lastHttpResource;
    private long directoryChecked, lastCpuTime, lastCpuTick;
    private int cpuPercent = -1;
    private final ArrayDeque<String> recentEvents = new ArrayDeque<>();
    private String pendingReport;
    private static final int EXPORT_REPORT = 22;
    private DefaultBandwidthMeter bandwidth;
    private final Runnable watchdog = new Runnable() {
        @Override public void run() {
            if (guideVisible || playbackFailed || ejectingTape) return;
            long now = SystemClock.elapsedRealtime();
            androidx.media3.exoplayer.DecoderCounters counters = player.getVideoDecoderCounters();
            long cpu = android.os.Process.getElapsedCpuTime();
            if (lastCpuTick != 0 && lastCpuTick < now) cpuPercent = (int)((cpu - lastCpuTime) * 100 / (now - lastCpuTick));
            lastCpuTime = cpu; lastCpuTick = now;
            if (!player.isPlaying() || counters == null || player.getVideoFormat() == null) {
                lastFrameChange = now;
            } else {
                counters.ensureUpdated();
                if (counters.renderedOutputBufferCount != lastFrameCount) {
                    lastFrameCount = counters.renderedOutputBufferCount;
                    lastFrameChange = now;
                    if (activeMovie != null && !movieActivityUrl.isEmpty() && now >= movieActivityAt) {
                        movieActivityAt = now + 15_000;
                        String address = movieActivityUrl;
                        studioLoader.execute(() -> {
                            try { get(address); } catch (Exception ignored) { /* Playback is independent of activity. */ }
                        });
                    }
                } else if (now - lastFrameChange >= 12_000) {
                    recover("Video decoder stalled");
                    return;
                }
            }
            video.postDelayed(this, 2000);
        }
    };
    private final LruCache<String, Bitmap> posters = new LruCache<String, Bitmap>(6 * 1024 * 1024) {
        @Override protected int sizeOf(String address, Bitmap image) { return image.getByteCount(); }
    };
    private final Runnable playbackDeadline = () -> recover("Studio did not deliver video before the deadline", true);
    private final Runnable continueLive = () -> {
        if (tunedChannel != null && !guideVisible) {
            trackLiveProgram();
            if (!hasUpcomingProgram) refreshOnAirGuide(tunedChannel);
            showBuffering("Connecting to the studio…", true);
            waitForPlayback();
            startStream(tunedChannel.liveUrl(liveRetries, phoneLayout), true);
        }
    };
    private boolean directoryLoading = false;
    private boolean readInitialCache = true;
    private boolean directoryStale;
    private final Set<String> staleGuides = new HashSet<>();
    private final Set<String> unreachableStudios = new HashSet<>();
    private GuideCache guideCache;
    private String lastGuideFocusTag = "";
    private ArtworkStore artworkStore;
    private final ExecutorService posterLoader = Executors.newFixedThreadPool(3);
    private final ConcurrentHashMap<String, FutureTask<Bitmap>> artworkPending = new ConcurrentHashMap<>();
    private final ExecutorService movieCatalogLoader = Executors.newSingleThreadExecutor();
    private final ExecutorService movieCoverLoader = Executors.newFixedThreadPool(2);
    private final ExecutorService studioLoader = Executors.newFixedThreadPool(4);
    private final ExecutorService recoveryLoader = Executors.newSingleThreadExecutor();
    private final ExecutorService updateLoader = Executors.newSingleThreadExecutor();
    private final ExecutorService departureLoader = new ThreadPoolExecutor(0, 1, 10, TimeUnit.SECONDS,
            new ArrayBlockingQueue<>(8), new ThreadPoolExecutor.DiscardOldestPolicy());
    private static final String UPDATE_RESULT = BuildConfig.APPLICATION_ID + ".UPDATE_RESULT";
    private static final String UPDATE_PERMISSION = BuildConfig.APPLICATION_ID + ".permission.UPDATE_RESULT";
    private static final int INSTALL_SETTINGS_REQUEST = 21;
    private FireTvUpdate pendingUpdate;
    private String latestUpdateNotes = "";
    private boolean updateBusy, resumed;
    private int updateSession = -1;
    private boolean sessionCommitted, installerOpened;
    private Intent installConfirmation;
    private final BroadcastReceiver updateResult = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            if (updateSession < 0 || intent.getIntExtra(PackageInstaller.EXTRA_SESSION_ID, -1) != updateSession) return;
            int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
            if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                installConfirmation = intent.getParcelableExtra(Intent.EXTRA_INTENT);
                if (installConfirmation == null) {
                    abandonUpdate(updateSession);
                    finishUpdate("Fire TV did not provide an installation prompt. Try again.");
                } else {
                    openInstallConfirmation();
                }
            } else if (status == PackageInstaller.STATUS_SUCCESS) {
                pendingUpdate = null;
                finishUpdate("Update installed.");
            } else if (status == PackageInstaller.STATUS_FAILURE_ABORTED) {
                finishUpdate("Installation canceled. Select Updates to try again.");
            } else if (status == PackageInstaller.STATUS_FAILURE_BLOCKED && !canInstallUpdates()) {
                finishUpdate("Fire TV blocked the update. Allow ChannelForge TV to install unknown apps and try again.");
            } else {
                finishUpdate("Fire TV could not install the update. Select Updates to try again.");
            }
        }
    };
    private LinearLayout liveRail;
    private LinearLayout movieRail;
    private final Map<String, List<Channel>> channelsByStudio = new HashMap<>();
    private final Set<String> loadingGuides = new HashSet<>();
    private String guideStudio = "", guideSearch = "";
    private boolean guideSortByRating;
    private int guideOffset;
    private LinearLayout homeLiveContent, homeCinemaContent, homePopularContent, homePersonalContent;
    private String homeLiveKey = "", homeCinemaAddress = "", homePersonalKey;
    private List<VaultItem> homeCinemaMovies = Collections.emptyList();
    private List<VaultItem> homePopularMovies = Collections.emptyList();
    private volatile JSONArray homeCampaigns = new JSONArray();
    private final String homeSeed = Long.toHexString(new Random().nextLong());
    private final Map<String,Integer> homeLiveRanks = new HashMap<>(), homeMovieRanks = new HashMap<>();
    private final ExecutorService homeCatalogLoader = Executors.newFixedThreadPool(2);
    private long homeCatalogAt;
    private int homeCatalogGeneration;
    private final Set<View> homeFeedbackBound = Collections.newSetFromMap(new WeakHashMap<>());
    private TextView programTitle, programTime, programElapsed, programDuration;
    private ProgressBar programProgress;
    private ImageView programArtwork, landscapeProgramArtwork;
    private Channel previewChannel;
    private final Runnable previewClock = new Runnable() {
        @Override public void run() {
            if (!resumed || !guideVisible || activePage != Page.LIVE || previewChannel == null) return;
            updateProgram(previewChannel);
            programArtwork.postDelayed(this, 3000);
        }
    };
    private ScrollView channelScroll;
    private boolean cinemaScreen;
    private Creator currentStudio;
    private int movieRequest = 0;
    private boolean moviePageLoading, movieShelfLoaded;
    private int nextMovieOffset = -1;
    private LinearLayout movieShelf;
    private TextView moreMovies;
    private String selectedPlaylist = "";
    private static final String PREFS = "channel_forge_tv";
    private static final String PAIRED_CREATOR = "paired_creator_url";
    private static final long DIRECTORY_REFRESH_MS = 60_000L;
    private static final long DIRECTORY_RETRY_MS = 10_000L;
    private static final int MOVIE_PAGE_SIZE = 12;
    private static final long METADATA_DEADLINE_MS = 20_000L;
    private static final int MAX_METADATA_BYTES = 24 * 1024 * 1024;
    private final Runnable directoryRetry = this::loadDirectory;
    private final Runnable directoryRefresh = new Runnable() {
        @Override public void run() {
            if (guideVisible && resumed) loadDirectory();
            if (guide != null) guide.postDelayed(this, DIRECTORY_REFRESH_MS);
        }
    };

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        menuSounds = new SoundPool.Builder().setMaxStreams(1)
                .setAudioAttributes(new android.media.AudioAttributes.Builder()
                        .setUsage(android.media.AudioAttributes.USAGE_ASSISTANCE_SONIFICATION)
                        .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SONIFICATION).build()).build();
        menuSounds.setOnLoadCompleteListener((pool, sample, status) -> menuSoundReady = status == 0);
        menuTick = menuSounds.load(this, R.raw.navigation, 1);
        PackageManager features = getPackageManager();
        phoneLayout = features.hasSystemFeature(PackageManager.FEATURE_TOUCHSCREEN)
                && !features.hasSystemFeature(PackageManager.FEATURE_LEANBACK)
                && !features.hasSystemFeature("android.hardware.type.television");
        tvTheme = !phoneLayout && (features.hasSystemFeature("amazon.hardware.fire_tv")
                || features.hasSystemFeature(PackageManager.FEATURE_LEANBACK)
                || features.hasSystemFeature("android.hardware.type.television"));
        if (phoneLayout) {
            setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_FULL_USER);
            getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_FULLSCREEN);
        } else {
            setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE);
            getWindow().getDecorView().setSystemUiVisibility(5894);
        }
        guideCache = new GuideCache(getFilesDir());
        artworkStore = new ArtworkStore(getCacheDir());
        buildUi();
        getWindow().getDecorView().getViewTreeObserver().addOnGlobalFocusChangeListener((oldFocus,newFocus) -> {
            if (newFocus != null && newFocus.getTag() instanceof String
                    && ((String)newFocus.getTag()).startsWith("compact-")) lastGuideFocusTag = (String)newFocus.getTag();
        });
        registerUpdateResult();
        loadDirectory();
        guide.postDelayed(directoryRefresh, DIRECTORY_REFRESH_MS);
        checkUpdates(false);
    }

    @SuppressLint("UnspecifiedRegisterReceiverFlag") // Earlier Fire OS versions use the signature permission.
    private void registerUpdateResult() {
        IntentFilter updateFilter = new IntentFilter(UPDATE_RESULT);
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(updateResult, updateFilter, UPDATE_PERMISSION, null, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(updateResult, updateFilter, UPDATE_PERMISSION, null);
        }
    }

    private TextView text(String value, int size, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextColor(Color.WHITE);
        view.setTextSize(Math.max(9, size - 1));
        view.setPadding(dp(11), dp(5), dp(11), dp(5));
        if (bold) view.setTypeface(Typeface.DEFAULT_BOLD);
        return view;
    }

    private int dp(int value){return Math.round(value*getResources().getDisplayMetrics().density);}
    private int color(String value){return Color.parseColor(value);}
    private GradientDrawable surface(int[] colors,int strokeColor,int strokeWidth,int radius){GradientDrawable value=new GradientDrawable(GradientDrawable.Orientation.TL_BR,colors);value.setCornerRadius(dp(radius));if(strokeWidth>0)value.setStroke(dp(strokeWidth),strokeColor);return value;}
    private LinearLayout panel(){LinearLayout value=new LinearLayout(this);value.setOrientation(LinearLayout.VERTICAL);value.setPadding(dp(10),dp(9),dp(10),dp(9));value.setBackground(tvTheme ? tvSurface(false) : surface(new int[]{color("#101938"),color("#090B20")},color("#174F75"),1,10));return value;}
    private TextView sectionTitle(String value,String accent){TextView title=text(value,14,true);title.setTextColor(color(accent));title.setLetterSpacing(.10f);return title;}
    private void addGap(LinearLayout parent,int height){Space gap=new Space(this);parent.addView(gap,new LinearLayout.LayoutParams(1,dp(height)));}

    private void buildUi() {
        FrameLayout root = new FrameLayout(this); activityRoot = root; root.setBackground(surface(new int[]{color("#050616"),color("#25073D"),color("#070312")},0,0,0));
        video = new PlayerView(this);
        DefaultHttpDataSource.Factory http = new DefaultHttpDataSource.Factory()
                .setUserAgent("ChannelForge-TV/" + BuildConfig.VERSION_NAME)
                .setConnectTimeoutMs(6000).setReadTimeoutMs(10000);
        // Start around SD until the first transfers yield an estimate for this network.
        bandwidth = new DefaultBandwidthMeter.Builder(this)
                .setInitialBitrateEstimate(phoneLayout ? 380_000L : 1_000_000L).build();
        player = new ExoPlayer.Builder(this, new DefaultRenderersFactory(this).setEnableDecoderFallback(true))
                .setMediaSourceFactory(new DefaultMediaSourceFactory(http))
                .setLoadControl(new DefaultLoadControl.Builder().setBufferDurationsMs(20000, 45000, 3500, 6000).build())
                .setBandwidthMeter(bandwidth)
                .setAudioAttributes(AudioAttributes.DEFAULT, true)
                .build();
        viewerQuality = PlaybackQuality.fromSavedBitrate(
                getSharedPreferences(PREFS, MODE_PRIVATE).getInt("playback_quality_cap", Integer.MAX_VALUE));
        player.setTrackSelectionParameters(player.getTrackSelectionParameters().buildUpon()
                .setPreferredAudioLanguage("en").build());
        refreshVideoQuality();
        player.addAnalyticsListener(new androidx.media3.exoplayer.analytics.AnalyticsListener() {
            private final androidx.media3.common.Timeline.Window eventWindow = new androidx.media3.common.Timeline.Window();

            private boolean currentLoad(EventTime time) {
                if (guideVisible || viewerLease == null || player.getCurrentMediaItem() == null) return false;
                return time.timeline.isEmpty() || viewerLease.equals(time.timeline.getWindow(time.windowIndex, eventWindow).mediaItem.mediaId);
            }

            @Override public void onVideoDecoderInitialized(EventTime time, String name, long timestamp, long duration) {
                decoderName = name;
            }

            @Override public void onLoadCompleted(EventTime time, LoadEventInfo load, MediaLoadData media) {
                if (!currentLoad(time)) return;
                if (media.dataType == C.DATA_TYPE_MEDIA && load.bytesLoaded > 0) {
                    segmentLoads++;
                    segmentLoadBytes += load.bytesLoaded;
                    segmentLoadMs += load.loadDurationMs;
                    slowestSegmentMs = Math.max(slowestSegmentMs, load.loadDurationMs);
                } else if (media.dataType == C.DATA_TYPE_MANIFEST) {
                    slowestManifestMs = Math.max(slowestManifestMs, load.loadDurationMs);
                } else {
                    return;
                }
                recordDeliveryHeaders(load.responseHeaders);
            }

            @Override public void onLoadError(EventTime time, LoadEventInfo load, MediaLoadData media,
                                              IOException error, boolean canceled) {
                if (!currentLoad(time)) return;
                if (media.dataType == C.DATA_TYPE_MEDIA) segmentErrors++;
                else if (media.dataType == C.DATA_TYPE_MANIFEST) manifestErrors++;
                if (error instanceof androidx.media3.datasource.HttpDataSource.InvalidResponseCodeException) {
                    androidx.media3.datasource.HttpDataSource.InvalidResponseCodeException http =
                            (androidx.media3.datasource.HttpDataSource.InvalidResponseCodeException) error;
                    lastHttpCode = http.responseCode;
                    lastHttpResource = media.dataType == C.DATA_TYPE_MANIFEST ? "manifest" :
                            media.dataType == C.DATA_TYPE_MEDIA ? "segment" : "other";
                    recordDeliveryHeaders(http.headerFields);
                }
            }
        });
        video.setPlayer(player);
        video.setResizeMode(AspectRatioFrameLayout.RESIZE_MODE_FIT);
        video.setUseController(false);
        video.setKeepContentOnPlayerReset(true);
        video.setFocusable(false);
        video.setVisibility(View.GONE);
        root.addView(video, new FrameLayout.LayoutParams(-1, -1));
        int deviceMode = getResources().getConfiguration().uiMode & android.content.res.Configuration.UI_MODE_TYPE_MASK;
        touchDevice = !tvTheme && deviceMode != android.content.res.Configuration.UI_MODE_TYPE_TELEVISION
                && getPackageManager().hasSystemFeature(android.content.pm.PackageManager.FEATURE_TOUCHSCREEN);
        buildGuideUi(root);
        if (touchDevice) {
            touchGuideButton = focusButton("←  LIVE TV GUIDE");
            touchGuideButton.setContentDescription("Stop live TV and return to the guide");
            touchGuideButton.setMinHeight(dp(48));
            touchGuideButton.setVisibility(View.GONE);
            touchGuideButton.setOnClickListener(view -> returnToGuide());
            FrameLayout.LayoutParams liveNavigation = new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.END);
            liveNavigation.setMargins(dp(12), dp(12), dp(12), 0);
            root.addView(touchGuideButton, liveNavigation);
        }
        bufferPanel = panel();
        bufferPanel.setGravity(Gravity.CENTER);
        bufferSpinner = new ProgressBar(this);
        bufferPanel.addView(bufferSpinner, new LinearLayout.LayoutParams(dp(38), dp(38)));
        bufferLabel = text("", 18, true);
        bufferLabel.setGravity(Gravity.CENTER);
        bufferPanel.addView(bufferLabel, new LinearLayout.LayoutParams(-1, -2));
        if (phoneLayout) {
            touchRetry = focusButton("↻  Retry");
            touchRetry.setOnClickListener(v -> retrySelection());
            bufferPanel.addView(touchRetry);
            touchDebugger = focusButton("Diagnostics");
            touchDebugger.setOnClickListener(v -> showDiagnostics());
            bufferPanel.addView(touchDebugger);
        }
        bufferPanel.setVisibility(View.GONE);
        root.addView(bufferPanel, new FrameLayout.LayoutParams(playbackPanelWidth(), -2, Gravity.CENTER));
        bannerPanel = new LinearLayout(this);
        bannerPanel.setGravity(Gravity.CENTER_VERTICAL);
        bannerPanel.setPadding(dp(12), dp(8), dp(12), dp(8));
        bannerPanel.setBackground(surface(new int[]{color("#111938"),color("#290A3E")},color("#12DFF9"),2,12));
        banner = text("", 18, true);
        bannerPanel.setVisibility(View.GONE);
        FrameLayout.LayoutParams bp = new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM);
        bp.setMargins(dp(35), 0, dp(35), dp(35));
        root.addView(bannerPanel, bp);
        if (tvTheme) buildLiveControls(root);
        TextView eject = focusButton("⏏  EJECT MOVIE");
        FrameLayout.LayoutParams ejectLayout = new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.RIGHT);
        ejectLayout.setMargins(0, dp(12), dp(16), 0);
        eject.setVisibility(View.GONE);
        eject.setOnClickListener(v -> ejectMovie());
        root.addView(eject, ejectLayout);
        TextView quality = focusButton("QUALITY");
        quality.setOnClickListener(view -> choosePlaybackQuality());
        quality.setVisibility(View.GONE);
        FrameLayout.LayoutParams qualityLayout = new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.START);
        qualityLayout.setMargins(dp(12), dp(12), 0, 0);
        root.addView(quality, qualityLayout);
        video.setControllerVisibilityListener((PlayerView.ControllerVisibilityListener) visibility -> {
            eject.setVisibility(visibility == View.VISIBLE && activeMovie != null && !ejectingTape
                    && cassetteMotion == null ? View.VISIBLE : View.GONE);
            quality.setVisibility(visibility == View.VISIBLE && !guideVisible && !ejectingTape
                    && cassetteMotion == null ? View.VISIBLE : View.GONE);
        });
        if (phoneLayout) root.setFitsSystemWindows(true);
        setContentView(root);
        if (tvTheme) guide.post(this::focusHomeNavigation);
        else if (!phoneLayout) updateButton.requestFocus();
        player.addListener(new Player.Listener() {
            @Override public void onEvents(Player source, Player.Events events) {
                if (events.containsAny(Player.EVENT_PLAY_WHEN_READY_CHANGED, Player.EVENT_PLAYBACK_STATE_CHANGED))
                    updatePlaybackScreenAwake();
            }

            @Override public void onPlaybackStateChanged(int state) {
                if (guideVisible || recovering || ejectingTape || playbackFailed) return;
                if (state == Player.STATE_BUFFERING) {
                    if (renderedFrame && player.getPlayWhenReady() && rebufferStarted == 0) {
                        rebufferStarted = SystemClock.elapsedRealtime();
                        rebufferCount++;
                        video.postDelayed(lowerQuality, 2500);
                    }
                    showBuffering("Buffering video…", true);
                    waitForPlayback();
                } else if (state == Player.STATE_READY) {
                    long stalledFor = finishRebuffer();
                    if (tunedChannel != null && player.getPlayWhenReady() && stalledFor >= 2000 && liveStallsRepeated()) {
                        recover("Live TV keeps buffering");
                        return;
                    }
                    if (revealMovie != null) revealMovie.run();
                    if (!player.getPlayWhenReady()) clearPlaybackDeadline();
                } else if (state == Player.STATE_ENDED) {
                    clearPlaybackDeadline();
                    if (tunedChannel != null && tunedChannel.airUntil > 0 && tunedChannel.airUntil <= System.currentTimeMillis() + 1000) {
                        showBuffering("Broadcast finished. Press Back for the guide.", false);
                    } else if (tunedChannel != null) {
                        if (tunedProgramEnd > System.currentTimeMillis() + 2500 || tunedProgramEnd == 0)
                            recover("Live stream ended before the scheduled transition");
                        else retuneAtBoundary();
                    } else if (activeMovie != null) {
                        movieFinished = true;
                        ejectMovie();
                    } else returnToGuide();
                }
            }

            @Override public void onRenderedFirstFrame() {
                if (guideVisible || recovering || ejectingTape || playbackFailed) return;
                renderedFrame = true;
                if (firstFrameMs < 0) {
                    firstFrameMs = SystemClock.elapsedRealtime() - tuneStarted;
                    android.util.Log.i("ChannelForgePlayback", "First frame in " + firstFrameMs
                            + " ms via " + deliveryPath);
                }
                if (player.getPlayWhenReady()) hidePlaybackBuffer();
                if (tunedChannel != null) showChannelBanner(tunedChannel);
                showUpcomingIfPlaying();
            }

            @Override public void onIsPlayingChanged(boolean playing) {
                if (playing && renderedFrame && !guideVisible && !recovering && !ejectingTape && !playbackFailed) {
                    hidePlaybackBuffer();
                    showUpcomingIfPlaying();
                } else if (!playing) video.removeCallbacks(resetPlaybackRetries);
            }

            @Override public void onPlayerError(PlaybackException error) {
                if (guideVisible || recovering || ejectingTape || playbackFailed) return;
                lastErrorCode = error.errorCode;
                Throwable cause = error.getCause();
                while (cause != null && !(cause instanceof HttpDataSource.InvalidResponseCodeException))
                    cause = cause.getCause();
                lastHttpCode = 0;
                lastHttpResource = null;
                if (cause instanceof HttpDataSource.InvalidResponseCodeException) {
                    HttpDataSource.InvalidResponseCodeException failure = (HttpDataSource.InvalidResponseCodeException) cause;
                    lastHttpCode = failure.responseCode;
                    String path = failure.dataSpec.uri.getPath();
                    lastHttpResource = path != null && path.endsWith(".ts") ? "segment"
                            : path != null && path.endsWith(".m3u8") ? "manifest" : "other";
                }
                String reason = lastHttpCode == 503 || lastHttpCode == 429 ? "Studio is busy"
                        : lastHttpCode == 502 || lastHttpCode == 504 ? "Studio relay is unavailable"
                        : lastHttpCode == 404 || lastHttpCode == 410 ? "Studio address or media expired"
                        : error.errorCode == PlaybackException.ERROR_CODE_BEHIND_LIVE_WINDOW ? "Live window moved"
                        : error.errorCode >= 4000 && error.errorCode < 5000 ? "Video decoder error"
                        : "Studio connection interrupted";
                recover(reason);
            }
        });
    }

    private void buildGuideUi(FrameLayout root) {
        navButtons.clear();
        phoneMenuShade = null;
        phoneContent = null;
        phoneHeader = phoneHeaderLine = null;
        int width = getResources().getConfiguration().screenWidthDp;
        int height = getResources().getConfiguration().screenHeightDp;
        phonePortrait = phoneLayout && (height > width || width < 540);
        compactTouchLayout = phoneLayout ? phonePortrait : touchDevice && width < 850;
        boolean compact = width < 800 || height < 450;
        guide = new LinearLayout(this); guide.setOrientation(LinearLayout.VERTICAL);
        int inset = dp(phoneLayout ? 8 : tvTheme ? 12 : compact ? 10 : 14);
        guide.setPadding(inset,dp(phoneLayout ? 4 : tvTheme ? 8 : 9),inset,dp(phoneLayout ? 5 : tvTheme || compact ? 9 : 13));
        guide.setBackground(new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                tvTheme ? new int[]{color("#080F1B"), color("#0B1621"), color("#08141D")}
                        : phoneLayout ? new int[]{color("#04091A"), color("#070C1C"), color("#190B35")}
                        : new int[]{color("#050F20"), color("#09152B"), color("#20103D")}));
        LinearLayout header=new LinearLayout(this);header.setGravity(Gravity.CENTER_VERTICAL);header.setPadding(0,0,0,dp(phoneLayout || tvTheme ? 4 : 8));
        phoneHeader = header;
        TextView menu = focusButton("☰");
        menu.setContentDescription("Toggle navigation menu");
        menu.setPadding(dp(12), 0, dp(12), 0);
        menu.setOnClickListener(v -> toggleMenu());
        header.addView(menu);
        ImageView logo=new ImageView(this);
        logo.setImageResource(R.drawable.channel_forge_viewer_brand);
        logo.setScaleType(ImageView.ScaleType.FIT_CENTER);
        int logoSize = dp(phoneLayout || compact || tvTheme ? 36 : 40);
        logo.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        header.addView(logo,new LinearLayout.LayoutParams(logoSize,logoSize));
        LinearLayout brandBox=new LinearLayout(this);brandBox.setOrientation(LinearLayout.VERTICAL);
        TextView brand=text("CHANNELFORGE TV",
                compact ? 16 : 20, true);
        brand.setTextColor(color("#FFF229"));brand.setLetterSpacing(compact ? .08f : .16f);
        brand.setSingleLine(true);
        brand.setEllipsize(android.text.TextUtils.TruncateAt.END);
        brand.setPadding(dp(compact ? 5 : 18), dp(3), dp(5), dp(3));
        if (neonTheme()) applyPhoneWordmark(brand, tvTheme ? 23 : phonePortrait ? 16 : compact ? 18 : 22);
        if (phonePortrait) {
            brand.setSingleLine(true);
            brand.setEllipsize(TextUtils.TruncateAt.END);
        }
        brandBox.addView(brand);
        if (phoneLayout) brandBox.addView(phoneRule());
        else if (!tvTheme && !compact) {
            TextView subtitle=text("THE COMMUNITY DIAL",11,true);
            subtitle.setTextColor(color("#55EFFF"));subtitle.setLetterSpacing(.28f);
            subtitle.setSingleLine(true);
            subtitle.setPadding(dp(18), 0, dp(5), dp(6));
            brandBox.addView(subtitle);
        }
        header.addView(brandBox,new LinearLayout.LayoutParams(0,-2,1));
        updateButton = focusButton(installedVersionLabel());
        updateButton.setOnClickListener(v -> openPage(Page.SYSTEM));
        LinearLayout.LayoutParams updateLayout = new LinearLayout.LayoutParams(-2, -2);
        updateLayout.setMarginStart(dp(6));
        header.addView(updateButton, updateLayout);
        guide.addView(header);
        if (compact) {
            for (TextView control : new TextView[]{menu, updateButton}) {
                control.setTextSize(11);
                control.setSingleLine(true);
                control.setMinHeight(dp(34));
                control.setPadding(dp(9), 0, dp(9), 0);
            }
            updateButton.setMaxWidth(dp(170));
            updateButton.setEllipsize(android.text.TextUtils.TruncateAt.END);
        }
        if (phonePortrait) {
            menu.setMinWidth(dp(44));
            menu.setMinHeight(dp(44));
            menu.setTextSize(19);
            updateButton.setMinHeight(dp(44));
            updateButton.setGravity(Gravity.CENTER);
            updateButton.setSingleLine(false);
            updateButton.setMaxLines(2);
            updateButton.setMaxWidth(dp(98));
            updateButton.setTextSize(11);
            updateLayout.leftMargin = dp(4);
        }
        if (phoneLayout) {
            menu.setBackground(phonePanel(false, 10));
            updateButton.setBackground(phonePanel(false, 10));
        }
        if (tvTheme) {
            menu.setTextSize(20);
            menu.setMinWidth(dp(42));
            menu.setMinHeight(dp(34));
            menu.setGravity(Gravity.CENTER);
            updateButton.setTextSize(12);
            updateButton.setMinHeight(dp(34));
        }
        menu.setId(View.generateViewId());
        updateButton.setId(View.generateViewId());
        menu.setNextFocusRightId(updateButton.getId());
        updateButton.setNextFocusLeftId(menu.getId());
        View line = phoneLayout ? phoneRule() : new View(this);
        if (!phoneLayout) line.setBackgroundColor(color(tvTheme ? "#23505F" : "#16DFF5"));
        phoneHeaderLine = line;
        guide.addView(line,new LinearLayout.LayoutParams(-1,dp(2)));
        status = text(phonePortrait ? "Finding channels…" : "●  CONNECTING TO THE PUBLIC CHANNEL DIRECTORY…", 12, true);
        status.setTextColor(color("#77F6A3"));
        if (!phonePortrait) status.setBackground(surface(new int[]{color("#111A3B"),color("#0A0B20")},color("#225E8B"),1,8));
        LinearLayout.LayoutParams statusLayout = new LinearLayout.LayoutParams(-1, -2);
        statusLayout.setMargins(0, dp(6), 0, dp(6));
        if (tvTheme) status.setBackground(tvSurface(false));
        guide.addView(status, statusLayout);
        if (tvTheme) addGap(guide, 5);
        LinearLayout columns = new LinearLayout(this);
        FrameLayout phoneWorkspace = phonePortrait ? new FrameLayout(this) : null;
        guide.addView(phonePortrait ? phoneWorkspace : columns, new LinearLayout.LayoutParams(-1, 0, 1));
        menuPanel = new LinearLayout(this);
        menuPanel.setOrientation(LinearLayout.VERTICAL);
        menuPanel.setBackground(tvTheme ? tvSurface(false)
                : surface(new int[]{color("#071319"), color("#0B1929")}, color("#215469"), 1, 9));
        navigationWidth = dp(phonePortrait ? Math.min(252, width - 27)
                : tvTheme ? Math.max(144, Math.min(180, width / 6))
                : Math.max(compact ? 112 : 129, Math.min(157, width / 7)));
        LinearLayout.LayoutParams menuLayout = new LinearLayout.LayoutParams(navigationWidth, -1);
        menuLayout.setMargins(0, 0, dp(9), 0);
        if (!phonePortrait) columns.addView(menuPanel, menuLayout);
        ScrollView navigationScroll = new ScrollView(this);
        navigationScroll.setFillViewport(true);
        navigationScroll.setVerticalScrollBarEnabled(false);
        LinearLayout menuContent = new LinearLayout(this);
        menuContent.setPadding(dp(6), dp(5), dp(6), dp(5));
        menuContent.setOrientation(LinearLayout.VERTICAL);
        if (phonePortrait) addPhoneDrawerHeader(menuContent);
        navigationRail = new LinearLayout(this);
        navigationRail.setOrientation(LinearLayout.VERTICAL);
        menuContent.addView(navigationRail);
        if (phonePortrait) addPhoneBackdrop(menuContent, 113);
        if (tvTheme && height >= 440) {
            menuContent.addView(new Space(this), new LinearLayout.LayoutParams(1, 0, 1));
            ImageView mark = new ImageView(this);
            mark.setImageResource(R.drawable.channel_forge_viewer_brand);
            mark.setAlpha(.46f);
            mark.setScaleType(ImageView.ScaleType.FIT_CENTER);
            mark.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            LinearLayout.LayoutParams markSize = new LinearLayout.LayoutParams(-1, dp(63));
            markSize.bottomMargin = dp(9);
            menuContent.addView(mark, markSize);
        }
        navigationScroll.addView(menuContent);
        menuPanel.addView(navigationScroll, new LinearLayout.LayoutParams(-1, -1));
        addNavigation("⌂", "Home", Page.HOME);
        addNavigation(neonTheme() ? "▣" : "◉", "Live TV Guide", Page.LIVE);
        addNavigation("▣", "Rewind Cinema", Page.CINEMA);
        addNavigation("▶", "Continue Watching", Page.CONTINUE);
        addNavigation("★", "Favorites", Page.FAVORITES);
        addNavigation("⚙", "System", Page.SYSTEM);
        if (tvTheme) {
            TextView home = navButtons.get(Page.HOME);
            menu.setNextFocusDownId(home.getId());
            home.setNextFocusUpId(menu.getId());
        }
        LinearLayout channelsPanel = panel();
        channelRail = new LinearLayout(this);
        channelRail.setOrientation(LinearLayout.VERTICAL);
        channelScroll = new ScrollView(this);
        channelScroll.setVerticalScrollBarEnabled(false);
        channelScroll.addView(channelRail);
        channelsPanel.addView(channelScroll, new LinearLayout.LayoutParams(-1, 0, 1));
        if (phonePortrait) {
            channelsPanel.setPadding(0, dp(4), 0, 0);
            channelsPanel.setBackground(null);
            phoneContent = channelsPanel;
            phoneWorkspace.addView(channelsPanel, new FrameLayout.LayoutParams(-1, -1));
            phoneMenuShade = new View(this);
            phoneMenuShade.setBackgroundColor(color("#A0000611"));
            phoneMenuShade.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            phoneMenuShade.setOnClickListener(v -> setMenuCollapsed(true));
            phoneWorkspace.addView(phoneMenuShade, new FrameLayout.LayoutParams(-1, -1));
            menuPanel.setClickable(true);
            phoneWorkspace.addView(menuPanel, new FrameLayout.LayoutParams(navigationWidth, -1, Gravity.START));
        } else {
            if (tvTheme) {
                channelsPanel.setPadding(0, 0, 0, 0);
                channelsPanel.setBackground(null);
            }
            columns.addView(channelsPanel, new LinearLayout.LayoutParams(0, -1, 1f));
        }
        syncStudioScreen();
        setMenuCollapsed(phoneLayout || compactTouchLayout);
        if (height >= 420 && !touchDevice && !tvTheme) {
            TextView help = text("↑↓  SURF CHANNELS     •     OK  WATCH / GUIDE     •     BACK  RETURN TO GUIDE", 10, true);
            help.setTextColor(color("#7184A9"));
            help.setSingleLine(true);
            guide.addView(help);
        }
        guide.setVisibility(guideVisible ? View.VISIBLE : View.GONE);
        root.addView(guide, 1, new FrameLayout.LayoutParams(-1,-1));
    }

    private GradientDrawable phonePanel(boolean purple, int radius) {
        return surface(new int[]{color(purple ? "#301348" : "#0D3148"), color("#080F24"),
                        color(purple ? "#1C0B2F" : "#061626")},
                color(purple ? "#D146F0" : "#29D9F9"), 1, radius);
    }

    private GradientDrawable tvSurface(boolean focused) {
        return surface(new int[]{color(focused ? "#163B50" : "#111F2C"), color("#0A1522")},
                color(focused ? "#57F1FF" : "#35536D"), focused ? 2 : 1, 8);
    }

    private void addTvShelfHeading(LinearLayout section, String label, String action, Runnable open) {
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        View bar = new View(this);
        bar.setBackground(surface(new int[]{color("#F041DE"), color("#D026C0")}, 0, 0, 2));
        row.addView(bar, new LinearLayout.LayoutParams(dp(4), dp(17)));
        TextView heading = text(label, 18, true);
        heading.setSingleLine(true);
        heading.setPadding(dp(8), dp(5), 0, dp(5));
        row.addView(heading, new LinearLayout.LayoutParams(0, -2, 1));
        guideControl(row, "View all ›", action, open, null);
        section.addView(row);
    }

    private boolean neonTheme() {
        return phoneLayout || tvTheme;
    }

    private View phoneRule() {
        View line = new View(this);
        line.setBackground(new GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT,
                new int[]{color("#00AC41F0"), color("#DD48F5"), color("#29E3FA"), color("#0029E3FA")}));
        line.setLayoutParams(new LinearLayout.LayoutParams(-1, dp(2)));
        return line;
    }

    private void applyPhoneWordmark(TextView title, int size) {
        SpannableString brand = new SpannableString("ChannelForge TV");
        brand.setSpan(new ForegroundColorSpan(color("#13E5FA")), 13, 15, 0);
        title.setText(brand);
        title.setTextColor(Color.WHITE);
        title.setTypeface(Typeface.create("sans-serif-condensed", Typeface.BOLD_ITALIC));
        title.setTextSize(size);
        title.setLetterSpacing(0);
        title.setPadding(dp(5), dp(3), dp(3), dp(3));
        title.setSingleLine(!phonePortrait);
        title.setMaxLines(phonePortrait ? 2 : 1);
    }

    private ImageView phoneBackdrop() {
        ImageView art = new ImageView(this);
        art.setImageResource(R.drawable.cinema_hero);
        art.setScaleType(ImageView.ScaleType.CENTER_CROP);
        art.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return art;
    }

    private void addPhoneBackdrop(LinearLayout column, int height) {
        addGap(column, 9);
        column.addView(phoneBackdrop(), new LinearLayout.LayoutParams(-1, dp(height)));
    }

    private void addPhoneDrawerHeader(LinearLayout column) {
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.channel_forge_viewer_brand);
        logo.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        row.addView(logo, new LinearLayout.LayoutParams(dp(46), dp(46)));
        TextView brand = text("", 16, true);
        applyPhoneWordmark(brand, 19);
        row.addView(brand, new LinearLayout.LayoutParams(0, -2, 1));
        TextView close = focusButton("×");
        close.setTextSize(22);
        close.setContentDescription("Close navigation menu");
        close.setMinHeight(dp(44));
        close.setBackgroundColor(Color.TRANSPARENT);
        close.setOnClickListener(v -> setMenuCollapsed(true));
        row.addView(close, new LinearLayout.LayoutParams(dp(44), -2));
        column.addView(row);
        column.addView(phoneRule());
        addGap(column, 6);
    }

    @Override public void onConfigurationChanged(android.content.res.Configuration configuration) {
        super.onConfigurationChanged(configuration);
        if (!phoneLayout || guide == null) return;

        boolean wasCollapsed = menuCollapsed;
        guide.removeCallbacks(directoryRefresh);
        guide.removeCallbacks(directoryRetry);
        if (programArtwork != null) programArtwork.removeCallbacks(previewClock);
        activityRoot.removeView(guide);
        liveRail = movieRail = auxiliaryPage = null;
        buildGuideUi(activityRoot);
        setMenuCollapsed(wasCollapsed);
        if (!creators.isEmpty()) {
            buildStudioRails();
            syncStudioScreen();
            if (movieShelfLoaded && currentStudio != null && currentStudio.cinemaSupported) renderMovies(currentStudio);
            showLoadedChannels();
        }
        guide.postDelayed(directoryRefresh, DIRECTORY_REFRESH_MS);
        if (directoryStale) guide.postDelayed(directoryRetry, DIRECTORY_RETRY_MS);
        bufferPanel.getLayoutParams().width = playbackPanelWidth();
        bufferPanel.requestLayout();
    }

    private int playbackPanelWidth() {
        return phoneLayout
                ? Math.min(dp(360), dp(getResources().getConfiguration().screenWidthDp - 24)) : dp(360);
    }

    private String installedVersionLabel() {
        return alphaVersionLabel(BuildConfig.VERSION_NAME).replace("Alpha V", "Alpha Version ");
    }

    private static String alphaVersionLabel(String version) {
        return "Alpha V" + (version.endsWith(".0") ? version.substring(0, version.length() - 2) : version);
    }

    private String get(String address) throws Exception {
        long deadline = SystemClock.elapsedRealtime() + METADATA_DEADLINE_MS;
        HttpURLConnection connection = (HttpURLConnection) new URL(address).openConnection();
        connection.setConnectTimeout(6000);
        connection.setReadTimeout(8000);
        connection.setRequestProperty("Accept", "application/json, application/x-mpegURL, */*");
        connection.setRequestProperty("User-Agent", "ChannelForgeTV/" + BuildConfig.VERSION_NAME);
        try {
            int code = connection.getResponseCode();
            if (code < 200 || code >= 300) throw new IOException("Creator returned HTTP " + code);
            try (InputStream input = connection.getInputStream()) {
                ByteArrayOutputStream payload = new ByteArrayOutputStream();
                byte[] buffer = new byte[8192];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    if (SystemClock.elapsedRealtime() > deadline) throw new IOException("Studio response timed out.");
                    if (payload.size() + count > MAX_METADATA_BYTES) throw new IOException("Studio response is too large.");
                    payload.write(buffer, 0, count);
                }
                return new String(payload.toByteArray(), StandardCharsets.UTF_8);
            }
        } finally {
            connection.disconnect();
        }
    }

    private void loadDirectory() {
        if(directoryLoading)return;
        directoryLoading=true;
        if (creators.isEmpty()) status.setText("Scanning the public ChannelForge directory…");
        boolean restore = readInitialCache;
        readInitialCache = false;
        studioLoader.execute(() -> {
            List<Creator> discovered = new ArrayList<>();
            boolean authoritative = false;
            Exception failure = null;
            String saved = guideCache.read("directory");
            List<Creator> cached = new ArrayList<>();
            try {
                if (!saved.isEmpty()) {
                    JSONObject snapshot = new JSONObject(saved);
                    cached.addAll(parseCreators(snapshot));
                    if (snapshot.optJSONArray("home_campaigns") != null) homeCampaigns = snapshot.getJSONArray("home_campaigns");
                }
            } catch (JSONException invalid) {
                android.util.Log.w("ChannelForgeGuide", "Invalid directory snapshot");
            }
            if (restore && !cached.isEmpty()) {
                runOnUiThread(() -> {
                    if (!isFinishing() && !isDestroyed() && creators.isEmpty()) {
                        directoryStale = true;
                        creators.addAll(cached);
                        renderCreators();
                    }
                });
            }
            for (String address : new String[]{BuildConfig.DIRECTORY_URL, BuildConfig.DIRECTORY_FALLBACK_URL}) {
                try {
                    String body = get(address);
                    JSONObject doc = new JSONObject(body);
                    if (doc.optJSONArray("home_campaigns") != null) homeCampaigns = doc.getJSONArray("home_campaigns");
                    List<Creator> incoming = parseCreators(doc);
                    boolean primary = address.equals(BuildConfig.DIRECTORY_URL);
                    authoritative = primary && doc.optBoolean("registrations_complete", true);
                    if (primary && (authoritative || doc.getJSONArray("creators").length() > 0)) {
                        JSONObject snapshot = registrationSnapshot(doc, saved, authoritative);
                        guideCache.write("directory", snapshot.toString());
                        discovered.addAll(parseCreators(snapshot));
                        break;
                    }
                    if (!incoming.isEmpty()) {
                        discovered.addAll(incoming);
                        for (Creator previous : cached) {
                            boolean found = false;
                            for (Creator row : discovered) if (row.id.equals(previous.id)) { found = true; break; }
                            if (!found) discovered.add(previous);
                        }
                        break;
                    }
                } catch (Exception error) { failure = error; }
            }
            boolean stale = !authoritative && discovered.isEmpty() && !cached.isEmpty();
            if (stale) discovered.addAll(cached);
            String paired = getSharedPreferences(PREFS, MODE_PRIVATE).getString(PAIRED_CREATOR, "");
            if (!paired.isEmpty() && !hasCreator(discovered, paired + "/exports/channels.m3u")) {
                try { discovered.add(readPairedCreator(paired)); }
                catch (Exception error) { if (failure == null) failure = error; }
            }
            final Exception resultError = failure;
            runOnUiThread(() -> applyDirectory(discovered, resultError, stale));
        });
    }

    private JSONObject registrationSnapshot(JSONObject current, String saved, boolean authoritative) throws JSONException {
        long now = System.currentTimeMillis();
        JSONArray rows = current.getJSONArray("creators");
        Set<String> incoming = new HashSet<>();
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = rows.optJSONObject(i);
            if (row == null) continue;
            incoming.add(row.optString("id",row.optString("playlist_url")));
            row.put("observed_on_device", now);
        }
        if (!authoritative && !saved.isEmpty()) {
            JSONArray previous;
            try { previous = new JSONObject(saved).getJSONArray("creators"); }
            catch (JSONException invalid) { previous = new JSONArray(); }
            for (int i = 0; i < previous.length(); i++) {
                JSONObject row = previous.optJSONObject(i);
                if (row == null || now - row.optLong("observed_on_device") > 7L * 86400 * 1000) continue;
                if (incoming.add(row.optString("id",row.optString("playlist_url")))) {
                    if (!"offline".equals(row.optString("state"))) row.put("state", "reconnecting");
                    rows.put(row);
                }
            }
        }
        return current;
    }

    private List<Creator> parseCreators(JSONObject doc) throws JSONException {
        List<Creator> result = new ArrayList<>();
        JSONArray rows = doc.getJSONArray("creators");
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = rows.optJSONObject(i);
            if (row == null || "offline".equals(row.optString("state"))
                    || (row.optString("state").isEmpty() && !row.optBoolean("online", true))) continue;
            String playlist = row.optString("playlist_url");
            if (playlist.isEmpty() || hasCreator(result, playlist)) continue;
            Creator creator = new Creator(row.optString("name", "Creator"), row.optString("description"),
                    playlist, row.optString("vault_url"), row.optString("status_url"), row.optBoolean("cinema_supported"));
            creator.id = row.optString("id", playlist);
            JSONArray numbers = row.optJSONArray("channel_numbers");
            if (numbers != null) for (int n = 0; n < numbers.length(); n++) {
                JSONObject number = numbers.optJSONObject(n);
                if (number != null) creator.channelNumbers.put(number.optString("id"), number.optString("number"));
            }
            creator.playbackOrigin = row.optString("playback_origin");
            creator.state = row.optString("state", row.optBoolean("online", true) ? "broadcasting" : "offline");
            creator.lastHeartbeat = row.optLong("last_heartbeat");
            creator.updatedAt = row.optLong("updated_at");
            result.add(creator);
        }
        return result;
    }

    private void applyDirectory(List<Creator> discovered, Exception failure, boolean stale) {
        directoryLoading = false;
        directoryChecked = System.currentTimeMillis();
        if (isFinishing() || isDestroyed()) return;
        guide.removeCallbacks(directoryRetry);
        directoryStale = stale;
        if (stale && guideVisible) guide.postDelayed(directoryRetry, DIRECTORY_RETRY_MS);
        if (discovered.isEmpty()) {
            creators.clear();
            channelsByStudio.clear();
            staleGuides.clear();
            unreachableStudios.clear();
            renderDirectoryRecovery(failure);
            return;
        }
        boolean changed = !sameCreators(discovered);
        for (Creator next : discovered) for (Creator old : creators) {
            if (!old.id.equals(next.id) || old.playlist.equals(next.playlist)) continue;
            if (old.playlist.equals(selectedPlaylist)) selectedPlaylist = next.playlist;
            if (old.playlist.equals(guideStudio)) guideStudio = next.playlist;
        }
        creators.clear();
        creators.addAll(discovered);
        Set<String> activeOrigins = new HashSet<>();
        for (Creator creator : creators) activeOrigins.add(creator.playlist);
        channelsByStudio.keySet().retainAll(activeOrigins);
        staleGuides.retainAll(activeOrigins);
        unreachableStudios.retainAll(activeOrigins);
        if (!activeOrigins.contains(guideStudio)) guideStudio = "";
        if (changed || liveRail == null) {
            renderCreators();
        } else {
            for (Creator creator : creators) {
                if (creator.playlist.equals(selectedPlaylist)) {
                    loadCreator(creator);
                    break;
                }
            }
        }
    }

    private boolean sameCreators(List<Creator> discovered) {
        if (creators.size() != discovered.size()) return false;
        for (int i = 0; i < creators.size(); i++) {
            Creator old = creators.get(i), current = discovered.get(i);
            if (!old.state.equals(current.state) || !old.id.equals(current.id) || !old.playlist.equals(current.playlist) || !old.name.equals(current.name)
                    || !old.description.equals(current.description) || !old.vault.equals(current.vault)
                    || !old.channelStatus.equals(current.channelStatus)
                    || !old.playbackOrigin.equals(current.playbackOrigin)
                    || old.cinemaSupported != current.cinemaSupported) return false;
        }
        return true;
    }

    private boolean hasCreator(List<Creator> values,String playlist){for(Creator creator:values)if(creator.playlist.equals(playlist))return true;return false;}

    private Creator readPairedCreator(String raw) throws Exception {
        String base=raw.trim().replaceAll("/+$","");
        if(base.endsWith("/api/public/channels"))base=base.substring(0,base.length()-"/api/public/channels".length());
        if(!base.startsWith("https://"))throw new IOException("Pairing URLs must use HTTPS");
        JSONObject state=new JSONObject(get(base+"/api/public/channels?guide=brief"));
        if(!state.has("channels"))throw new IOException("That URL is not a ChannelForge Creator");
        String host=Uri.parse(base).getHost();
        return new Creator(host==null?"Paired Creator":host,"Paired directly with this Fire TV",
                base+"/exports/channels.m3u",base+"/api/public/vault",base+"/api/public/channels",
                state.optBoolean("cinema_supported"));
    }

    private void renderDirectoryRecovery(Exception error){
        channelRail.removeAllViews();
        liveRail = null;
        movieRail = null;
        currentStudio = null;
        auxiliaryPage = null;
        ++movieRequest;
        status.setText(error == null ? "NO PUBLIC STUDIOS ONLINE" : "PUBLIC DIRECTORY UNAVAILABLE  •  SELECT SCAN TO RETRY");
        TextView retry = focusButton("↻  SCAN PUBLIC DIRECTORY");
        retry.setOnClickListener(v -> loadDirectory());
        channelRail.addView(sectionTitle("LIVE TV GUIDE","#5DEEFF"));
        TextView detail=text(error==null?"No public studios are online. Scan for channels to check again."
                :"The public directory is unreachable. Scan for channels to retry.",15,false);
        detail.setTextColor(color("#C6D1E7"));
        channelRail.addView(detail);
        channelRail.addView(retry);
        retry.requestFocus();
    }

    private void showPairingDialog(){
        EditText input=new EditText(this);input.setSingleLine(true);input.setHint("https://your-studio.trycloudflare.com");input.setText(getSharedPreferences(PREFS,MODE_PRIVATE).getString(PAIRED_CREATOR,""));input.setSelectAllOnFocus(true);input.setPadding(30,18,30,18);
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Pair ChannelForge Creator").setMessage("In Creator, open System → Publish worldwide and copy its HTTPS pairing URL.").setView(input).setNegativeButton("CANCEL",null).setNeutralButton("FORGET",(d,w)->{getSharedPreferences(PREFS,MODE_PRIVATE).edit().remove(PAIRED_CREATOR).apply();loadDirectory();}).setPositiveButton("PAIR",null).create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String address = input.getText().toString().trim();
            if (address.isEmpty()) { input.setError("Enter the Studio HTTPS URL"); return; }
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setEnabled(false);
            new Thread(() -> {
                try {
                    Creator creator = readPairedCreator(address);
                    runOnUiThread(() -> {
                        if (isFinishing() || isDestroyed() || !dialog.isShowing()) return;
                        getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(PAIRED_CREATOR,
                                address.replaceAll("/+$", "")).apply();
                        dialog.dismiss();
                        if (!hasCreator(creators, creator.playlist)) creators.add(creator);
                        unreachableStudios.remove(creator.playlist);
                        guideStudio = creator.playlist;
                        loadCreator(creator);
                    });
                } catch (Exception error) {
                    runOnUiThread(() -> {
                        if (!dialog.isShowing()) return;
                        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setEnabled(true);
                        input.setError("Could not reach this Studio. Check its HTTPS URL and try again.");
                    });
                }
            }, "studio-pairing").start();
        }));
        dialog.show();
    }

    private TextView focusButton(String label) {
        TextView button = text(label, 14, true);
        button.setTextColor(color("#DFFBFF"));
        button.setGravity(Gravity.CENTER_VERTICAL);
        button.setMinHeight(dp(38));
        button.setFocusable(true);
        button.setBackground(tvTheme ? tvSurface(false)
                : surface(new int[]{color("#151A3D"), color("#101127")}, color("#1BDFF5"), 1, 7));
        button.setOnFocusChangeListener((view, focused) -> {
            view.setBackground(tvTheme ? tvSurface(focused) : surface(focused
                    ? new int[]{color("#6A145C"), color("#231454")}
                    : new int[]{color("#151A3D"), color("#101127")},
                    focused ? color("#FF42C5") : color("#1BDFF5"), focused ? 2 : 1, 7));
            if (!tvTheme) {
                view.setScaleX(focused ? 1.018f : 1f);
                view.setScaleY(focused ? 1.018f : 1f);
                view.setTranslationZ(focused ? dp(5) : 0);
            }
        });
        return button;
    }

    private void renderCreators() {
        Creator selected = preferredCreator();
        loadCreator(cinemaScreen && !selected.cinemaSupported ? firstCinemaStudio(selected) : selected);
    }

    private Creator preferredCreator() {
        List<Creator> visible = reachableCreators();
        for (Creator creator : visible) if (creator.playlist.equals(selectedPlaylist)) return creator;
        return visible.isEmpty() ? creators.get(0) : visible.get(0);
    }

    private List<Creator> reachableCreators() {
        List<Creator> visible = new ArrayList<>();
        for (Creator creator : creators) {
            if (!unreachableStudios.contains(creator.playlist)) visible.add(creator);
        }
        return visible;
    }

    private void buildStudioRails() {
        channelRail.removeAllViews();
        auxiliaryPage = null;
        liveRail = new LinearLayout(this);
        liveRail.setOrientation(LinearLayout.VERTICAL);
        movieRail = new LinearLayout(this);
        movieRail.setOrientation(LinearLayout.VERTICAL);
        channelRail.addView(liveRail);
        channelRail.addView(movieRail);
        liveRail.addView(text("Finding live channels…", 14, false));
        movieRail.addView(text("Loading Rewind Cinema…", 14, false));
    }

    private void loadCreator(Creator creator) {
        currentStudio = creator;
        boolean changed = !creator.playlist.equals(selectedPlaylist) || liveRail == null || movieRail == null;
        selectedPlaylist = creator.playlist;
        if (changed) {
            ++movieRequest;
            movieGenre = movieRating = "";
            moviePageLoading = movieShelfLoaded = false;
            nextMovieOffset = -1;
            movieShelf = null;
            moreMovies = null;
            vaultItems.clear();
            channelIndex = 0;
            buildStudioRails();
        }
        syncStudioScreen();
        for (Creator studio : creators) loadStudioGuide(studio);
        showLoadedChannels();
        if (cinemaScreen && creator.cinemaSupported && !movieShelfLoaded && !moviePageLoading)
            loadMoviePage(creator, 0);
    }

    private void loadStudioGuide(Creator creator) {
        if (!loadingGuides.add(creator.playlist)) return;
        studioLoader.execute(() -> {
            List<Channel> loaded = null;
            String address = Uri.parse(creator.channelStatus).buildUpon().appendQueryParameter("guide", "extended").build().toString();
            boolean degraded = false;
            try {
                if (!creator.channelStatus.isEmpty()) {
                    loaded = parseOnlineChannels(get(address), address);
                }
            } catch (Exception unavailable) {
                android.util.Log.w("ChannelForgeGuide", "Studio EPG request failed: " + unavailable.getClass().getSimpleName());
            }
            if (loaded == null) {
                degraded = true;
                try {
                    String playlist = get(creator.playlist);
                    if (playlist.trim().startsWith("#EXTM3U")) loaded = parseM3u(playlist, creator.playlist);
                } catch (Exception unavailable) {
                    android.util.Log.w("ChannelForgeGuide", "Playlist fallback unavailable");
                }
            }
            final List<Channel> result = loaded;
            final boolean stale = degraded;
            runOnUiThread(() -> {
                loadingGuides.remove(creator.playlist);
                if (isFinishing() || isDestroyed() || !hasCreator(creators, creator.playlist)) return;
                boolean changed = result == null ? unreachableStudios.add(creator.playlist)
                        : unreachableStudios.remove(creator.playlist);
                if (changed) {
                    if (guideStudio.equals(creator.playlist) && result == null) guideStudio = "";
                    if (cinemaScreen && currentStudio == creator && result == null) {
                        Creator online = firstCinemaStudio(creator);
                        if (online != creator) { loadCreator(online); return; }
                    }
                }
                applyGuide(creator, result, stale);
            });
        });
    }

    private void applyGuide(Creator creator, List<Channel> rows, boolean stale) {
        if (isFinishing() || isDestroyed() || !hasCreator(creators, creator.playlist)) return;
        if (stale && rows != null) staleGuides.add(creator.playlist);
        else staleGuides.remove(creator.playlist);
        if (rows == null) {
            channelsByStudio.remove(creator.playlist);
        } else {
            List<Channel> prior = stale ? channelsByStudio.get(creator.playlist) : null;
            for (Channel channel : rows) {
                channel.studio = creator.name;
                channel.studioId = creator.id;
                if (!channel.automaticNumber && creator.channelNumbers.containsKey(channel.id))
                    channel.number = creator.channelNumbers.get(channel.id);
                if (prior == null) continue;
                for (Channel previous : prior) {
                    if ((!channel.id.isEmpty() && channel.id.equals(previous.id)) || channel.url.equals(previous.url)) {
                        channel.programs = previous.programs;
                        channel.airUntil = previous.airUntil;
                        if (channel.url.equals(previous.url)) {
                            channel.continuousUrl = previous.continuousUrl;
                            channel.fireTvUrl = previous.fireTvUrl;
                        }
                        break;
                    }
                }
            }
            channelsByStudio.put(creator.playlist, rows);
        }
        showLoadedChannels();
    }

    private void showLoadedChannels() {
        if (!guideVisible || liveRail == null) return;
        channels.clear();
        Map<String, Channel> unique = new java.util.LinkedHashMap<>();
        Map<String, Creator> origin = new HashMap<>();
        long now = System.currentTimeMillis();
        for (Creator studio : reachableCreators()) {
            if (activePage != Page.LIVE || guideStudio.isEmpty() || studio.playlist.equals(guideStudio)) {
                List<Channel> loaded = channelsByStudio.get(studio.playlist);
                if (loaded == null) continue;
                String name = studio.name.trim().toLowerCase(java.util.Locale.ROOT);
                boolean fresh = !staleGuides.contains(studio.playlist);
                for (Channel channel : loaded) {
                    if (channel.airUntil > 0 && channel.airUntil <= now) continue;
                    String key = !name.isEmpty() && channel.id.matches("[a-fA-F0-9]{16}") ? name + "/" + channel.id : channel.url;
                    Creator previous = origin.get(key);
                    boolean previousFresh = previous != null && !staleGuides.contains(previous.playlist);
                    if (previous == null || (fresh != previousFresh ? fresh : studio.updatedAt > previous.updatedAt)) {
                        origin.put(key, studio);
                        unique.put(key, channel);
                    }
                }
            }
        }
        Set<String> urls = new HashSet<>();
        for (Channel channel : unique.values()) if (urls.add(channel.url)) channels.add(channel);
        Collections.sort(channels, (left, right) -> Double.compare(channelNumberValue(left.number), channelNumberValue(right.number)));
        channelIndex = Math.min(channelIndex, Math.max(0, channels.size() - 1));
        if (tunedChannel != null) for (int index = 0; index < channels.size(); index++) {
            Channel refreshed = channels.get(index);
            if (refreshed.url.equals(tunedChannel.url)) {
                channelIndex = index;
                tunedChannel.number = refreshed.number;
                break;
            }
        }
        String name = currentStudio == null ? "Worldwide" : currentStudio.name;
        if (activePage == Page.LIVE) {
            name = "All studios";
            for (Creator studio : creators) {
                if (studio.playlist.equals(guideStudio)) { name = studio.name; break; }
            }
        }
        renderChannels(name);
        if (activePage == Page.HOME) renderHomeContent();
        if (activePage == Page.FAVORITES) syncStudioScreen();
    }

    private TextView navigationButton(String label) {
        TextView button = focusButton(label);
        button.setTextSize(phonePortrait ? 14 : 11);
        button.setMinHeight(dp(phonePortrait ? 43 : 30));
        button.setPadding(dp(9), dp(3), dp(8), dp(3));
        button.setMaxLines(1);
        button.setEllipsize(android.text.TextUtils.TruncateAt.END);
        if (tvTheme) {
            button.setMinHeight(dp(30));
            button.setTextSize(13);
        }
        return button;
    }

    private void addNavigation(String icon, String label, Page page) {
        TextView button = navigationButton(icon + (tvTheme ? " " : "  ") + label);
        if (tvTheme) {
            button.setId(View.generateViewId());
            button.setTextSize(13);
            button.setPadding(dp(7), dp(3), dp(5), dp(3));
            button.setMinHeight(dp(38));
            int previousIndex = navigationRail.getChildCount() - 1;
            if (previousIndex >= 0) {
                View previous = navigationRail.getChildAt(previousIndex);
                previous.setNextFocusDownId(button.getId());
                button.setNextFocusUpId(previous.getId());
            }
        }
        button.setTag(new String[]{icon, label});
        button.setContentDescription(label);
        button.setOnClickListener(v -> {
            playMenuSound();
            openPage(page);
        });
        button.setOnFocusChangeListener((view, focused) -> {
            if (focused) playMenuSound();
            navigationRail.post(this::repaintNavigation);
        });
        paintNavigation(button, page);
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(-1, -2);
        if (tvTheme) size.bottomMargin = dp(3);
        navigationRail.addView(button, size);
        navButtons.put(page, button);
    }

    private void paintNavigation(TextView button, Page page) {
        boolean selected = activePage == page;
        if (tvTheme && (button.isFocused() || selected && !navigationRail.hasFocus())) {
            button.setBackground(tvSurface(button.isFocused()));
        } else if (button.isFocused() || selected && !navigationRail.hasFocus()) {
            button.setBackground(surface(new int[]{color("#123648"), color("#10202C")},
                    color(button.isFocused() ? "#79F7FF" : "#25BBDB"), button.isFocused() ? 2 : 1, 7));
        } else button.setBackgroundColor(Color.TRANSPARENT);
        button.setTextColor(color(selected ? "#FFFFFF" : "#B7C8E5"));
    }

    private void repaintNavigation() {
        for (Map.Entry<Page, TextView> entry : navButtons.entrySet()) paintNavigation(entry.getValue(), entry.getKey());
    }

    private void toggleMenu() {
        playMenuSound();
        setMenuCollapsed(!menuCollapsed);
        if (!phonePortrait && activePage == Page.LIVE) showLoadedChannels();
    }

    private void playMenuSound() {
        long now = SystemClock.elapsedRealtime();
        if (!menuSoundReady || now - lastMenuSound < 65
                || Settings.System.getInt(getContentResolver(), Settings.System.SOUND_EFFECTS_ENABLED, 1) == 0) return;
        lastMenuSound = now;
        menuSounds.play(menuTick, .32f, .32f, 0, 0, 1f);
    }

    private void setMenuCollapsed(boolean collapsed) {
        boolean wasCollapsed = menuCollapsed;
        menuCollapsed = collapsed;
        menuPanel.getLayoutParams().width = !phonePortrait && menuCollapsed ? dp(phoneLayout ? 49 : 44) : navigationWidth;
        menuPanel.setVisibility(phonePortrait && collapsed ? View.GONE : View.VISIBLE);
        if (phonePortrait) {
            phoneMenuShade.setVisibility(collapsed ? View.GONE : View.VISIBLE);
            phoneContent.setImportantForAccessibility(collapsed ? View.IMPORTANT_FOR_ACCESSIBILITY_AUTO
                    : View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
            phoneHeader.setVisibility(collapsed ? View.VISIBLE : View.GONE);
            phoneHeaderLine.setVisibility(collapsed ? View.VISIBLE : View.GONE);
            status.setVisibility(View.GONE);
            menuPanel.animate().cancel();
            if (!collapsed && wasCollapsed && motionEnabled()) {
                menuPanel.setTranslationX(-navigationWidth);
                menuPanel.animate().translationX(0).setDuration(210).start();
            } else menuPanel.setTranslationX(0);
        }
        menuPanel.requestLayout();
        for (TextView button : navButtons.values()) {
            String[] parts = (String[]) button.getTag();
            button.setText(menuCollapsed ? parts[0] : parts[0] + (tvTheme ? " " : "  ") + parts[1]);
            if (phoneLayout && !phonePortrait) {
                button.setGravity(collapsed ? Gravity.CENTER : Gravity.CENTER_VERTICAL);
                button.setTextSize(collapsed ? 21 : 12);
                button.setMinHeight(dp(collapsed ? 40 : 35));
            } else if (tvTheme) {
                button.setGravity(collapsed ? Gravity.CENTER : Gravity.CENTER_VERTICAL);
                button.setTextSize(collapsed ? 20 : 13);
            }
        }
    }

    private void openPage(Page page) {
        if (phonePortrait && !menuCollapsed) setMenuCollapsed(true);
        if (activePage != page && channelScroll != null) channelScroll.scrollTo(0, 0);
        activePage = page;
        cinemaScreen = page == Page.CINEMA;
        if (cinemaScreen && currentStudio != null && !currentStudio.cinemaSupported) {
            Creator supported = firstCinemaStudio(currentStudio);
            if (supported != currentStudio) { loadCreator(supported); return; }
        }
        syncStudioScreen();
        if (page == Page.LIVE || page == Page.FAVORITES || page == Page.HOME) showLoadedChannels();
        if (cinemaScreen && currentStudio != null && currentStudio.cinemaSupported && !movieShelfLoaded && !moviePageLoading)
            loadMoviePage(currentStudio, 0);
    }

    private Creator firstCinemaStudio(Creator fallback) {
        for (Creator item : reachableCreators()) if (item.cinemaSupported) return item;
        return fallback;
    }

    private void syncStudioScreen() {
        if (channelRail == null) return;
        repaintNavigation();
        if (liveRail != null) liveRail.setVisibility(activePage == Page.LIVE ? View.VISIBLE : View.GONE);
        boolean showMovies = cinemaScreen && currentStudio != null && currentStudio.cinemaSupported;
        if (movieRail != null) movieRail.setVisibility(showMovies ? View.VISIBLE : View.GONE);
        if (auxiliaryPage != null && renderedAuxiliary == activePage
                && (activePage == Page.HOME || activePage == Page.SYSTEM)) return;
        if (auxiliaryPage != null) channelRail.removeView(auxiliaryPage);
        auxiliaryPage = null;
        if ((activePage == Page.LIVE && liveRail != null) || (showMovies && movieRail != null)) return;
        auxiliaryPage = new LinearLayout(this);
        renderedAuxiliary = activePage;
        auxiliaryPage.setOrientation(LinearLayout.VERTICAL);
        channelRail.addView(auxiliaryPage);
        if (activePage == Page.HOME) {
            buildHomePage();
        } else if (activePage == Page.FAVORITES) {
            auxiliaryPage.addView(sectionTitle("FAVORITE CHANNELS", "#63EFFF"));
            List<View> cards = new ArrayList<>();
            for (int i = 0; i < channels.size(); i++) {
                int index = i;
                Channel channel = channels.get(index);
                if (!isFavorite(channel)) continue;
                JSONObject current = programAt(channel, System.currentTimeMillis());
                String caption = "CH " + displayNumber(channel, index) + "  ·  "
                        + (current == null ? channel.studio : current.optString("title"));
                cards.add(collectionCard(channel.name, caption, channelArtwork(channel, current),
                        channel.logo, () -> play(channel)));
            }
            showCollection(cards, "Use the star in the guide to save a channel.");
        } else if (activePage == Page.CONTINUE) {
            auxiliaryPage.addView(sectionTitle("CONTINUE WATCHING", "#63EFFF"));
            showContinueWatching();
        } else if (activePage == Page.SYSTEM) {
            buildSystemPage();
        } else {
            auxiliaryPage.addView(text(cinemaScreen ? "No compatible movie studios are online."
                    : "Waiting for a public studio. Select Scan for Channels to retry.", 14, false));
            TextView retry = focusButton("↻ SCAN FOR CHANNELS");
            retry.setOnClickListener(v -> loadDirectory());
            auxiliaryPage.addView(retry);
        }
    }

    private void openSystemUpdates() {
        selectUpdate();
    }

    private void openSystemDiagnostics() {
        showDiagnostics();
    }

    private void buildSystemPage() {
        LinearLayout options = panel();
        if (phoneLayout) options.setBackground(phonePanel(false, 11));
        options.addView(sectionTitle("SYSTEM", "#53EFFF"));
        options.addView(homeTile("↻", "Check for Update", "Find a newer version of ChannelForge TV", this::openSystemUpdates));
        addGap(options, 7);
        options.addView(homeTile("◇", "Diagnostics",
                "View playback and connection details", this::openSystemDiagnostics));
        auxiliaryPage.addView(options);
    }

    private Channel homeCampaignChannel(long now) {
        JSONArray campaigns = homeCampaigns;
        for (int index = 0; index < campaigns.length(); index++) {
            JSONObject campaign = campaigns.optJSONObject(index);
            if (campaign == null || campaign.optString("creator_id").isEmpty() || campaign.optString("channel_id").isEmpty()
                    || guideTimeMillis(campaign, "ends_at") <= now) continue;
            long start = guideTimeMillis(campaign, "starts_at");
            if (start > now) continue;
            for (Channel channel : channels)
                if (campaign.optString("creator_id").equals(channel.studioId)
                        && campaign.optString("channel_id").equals(channel.id)) return channel;
        }
        return null;
    }

    private void addHomeCategories(LinearLayout parent) {
        LinearLayout row = new LinearLayout(this);
        String[] labels = {"◉ Live TV", "▣ Movies", "✦ Anime", "ϟ Action", "☻ Comedy", "★ Kids", "♡ Favorites"};
        String[] keys = {"live", "movies", "Anime", "Action", "Comedy", "kids", "favorites"};
        for (int index = 0; index < labels.length; index++) {
            String key = keys[index];
            TextView button = navigationButton(labels[index]);
            button.setTag("home-category:" + key);
            button.setTextSize(phonePortrait ? 12 : 14);
            button.setGravity(Gravity.CENTER);
            button.setPadding(dp(10), dp(9), dp(10), dp(9));
            button.setOnClickListener(view -> {
                if (key.equals("live")) { openPage(Page.LIVE); return; }
                if (key.equals("favorites")) { openPage(Page.FAVORITES); return; }
                movieGenre = key.equals("kids") || key.equals("movies") ? "" : key;
                movieKidsOnly = key.equals("kids");
                movieRating = ""; movieSearch = ""; movieDecade = "all";
                Creator creator = firstCinemaStudio(null);
                if (creator != null) {
                    movieShelfLoaded = false;
                    openPage(Page.CINEMA);
                    if (currentStudio != creator) loadCreator(creator);
                    else reloadMovieFilters(creator);
                } else openPage(Page.CINEMA);
            });
            int width = tvTheme ? Math.max(83,(tvShelfWidth()-42)/7) : 93;
            LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(dp(width), dp(tvTheme ? 36 : 48));
            size.setMarginEnd(dp(7));
            row.addView(button, size);
        }
        addGap(parent, 9);
        addHorizontalStrip(parent, row);
    }

    private void loadHomeDiscovery() {
        List<Creator> sources = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        for (Creator creator : reachableCreators())
            if (creator.cinemaSupported && !creator.vault.isEmpty() && seen.add(creator.id)) sources.add(creator);
        Collections.sort(sources, (a,b) -> Long.compare(HomeDiscovery.hash(a.id,homeSeed), HomeDiscovery.hash(b.id,homeSeed)));
        if (sources.size() > 6) sources = new ArrayList<>(sources.subList(0,6));
        StringBuilder signature = new StringBuilder();
        for (Creator creator : sources) signature.append(creator.vault).append('\n');
        String address = signature.toString();
        if (address.equals(homeCinemaAddress) && SystemClock.elapsedRealtime()-homeCatalogAt < 300000) return;
        homeCinemaAddress = address;
        homeCatalogAt = SystemClock.elapsedRealtime();
        int generation = ++homeCatalogGeneration;
        Set<String> available = new HashSet<>();
        for (Creator creator : sources) available.add(creator.id);
        List<VaultItem> retained = new ArrayList<>(), retainedRecent = new ArrayList<>();
        for (VaultItem item : homePopularMovies) if (available.contains(item.studioId)) retained.add(item);
        for (VaultItem item : homeCinemaMovies) if (available.contains(item.studioId)) retainedRecent.add(item);
        homePopularMovies = retained; homeCinemaMovies = retainedRecent;
        if (activePage == Page.HOME) paintHomeCinema();
        final Map<String,VaultItem> popular = new HashMap<>(), recent = new HashMap<>();
        for (Creator creator : sources) homeCatalogLoader.execute(() -> {
            List<VaultItem> choices = new ArrayList<>(), additions = new ArrayList<>();
            for (String sort : new String[]{"popular", "added"}) {
                if (isFinishing() || isDestroyed() || generation != homeCatalogGeneration) return;
                try {
                    String page = Uri.parse(creator.vault).buildUpon().appendQueryParameter("limit", "12")
                            .appendQueryParameter("sort", sort).appendQueryParameter("seed",homeSeed).build().toString();
                    List<VaultItem> items = parseVault(new JSONObject(get(page)));
                    for (VaultItem item : items) item.studioId = creator.id;
                    (sort.equals("added") ? additions : choices).addAll(items);
                } catch (Exception ignored) { /* Independent Studio failure: retain other choices. */ }
            }
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed() || generation != homeCatalogGeneration) return;
                for (VaultItem item : choices) {
                    VaultItem old = popular.get(item.releaseKey());
                    if (old == null || item.homeScore > old.homeScore) popular.put(item.releaseKey(),item);
                }
                for (VaultItem item : additions) {
                    recent.put(item.releaseKey(),item);
                    if (!popular.containsKey(item.releaseKey())) popular.put(item.releaseKey(),item);
                }
                List<VaultItem> picks = HomeDiscovery.rank(popular.values(), VaultItem::releaseKey, item -> item.homeScore,homeSeed,homeMovieRanks);
                homePopularMovies = new ArrayList<>(picks.subList(0,Math.min(8,picks.size())));
                List<VaultItem> latest = new ArrayList<>();
                for (VaultItem item : recent.values()) if (item.addedAt > 0) latest.add(item);
                Collections.sort(latest,(a,b) -> { int order = Long.compare(b.addedAt,a.addedAt); return order == 0 ? a.releaseKey().compareTo(b.releaseKey()) : order; });
                homeCinemaMovies = new ArrayList<>(latest.subList(0,Math.min(8,latest.size())));
                if (activePage == Page.HOME) paintHomeCinema();
            });
        });
    }

    private void buildHomePage() {
        homeLiveContent = panel();
        homeLiveKey = null;
        auxiliaryPage.addView(homeLiveContent);
        homePopularContent = panel();
        auxiliaryPage.addView(homePopularContent);
        homeCinemaContent = panel();
        auxiliaryPage.addView(homeCinemaContent);
        homePersonalContent = panel();
        if (phonePortrait || tvTheme) {
            for (LinearLayout shelf : new LinearLayout[]{homeLiveContent, homePopularContent, homeCinemaContent, homePersonalContent}) {
                shelf.setBackground(null);
                shelf.setPadding(dp(1), dp(3), dp(1), dp(5));
            }
        }
        homePersonalKey = null;
        auxiliaryPage.addView(homePersonalContent);
        renderHomeContent();
    }

    private void renderHomeContent() {
        if (homeLiveContent == null || homeCinemaContent == null) return;
        FocusBookmark bookmark = new FocusBookmark(homeLiveContent);
        long now = System.currentTimeMillis();
        List<Channel> ranked = HomeDiscovery.rank(channels, c -> c.url, c -> c.homeScore, homeSeed, homeLiveRanks);
        List<Channel> shelf = ranked.subList(0, Math.min(8, ranked.size()));
        Channel campaign = homeCampaignChannel(now);
        StringBuilder signature = new StringBuilder();
        signature.append(campaign == null ? "" : campaign.url);
        for (Channel channel : shelf) {
            JSONObject current = programAt(channel, now);
            signature.append(channel.url).append('\n').append(current == null ? "" : current.optString("start")).append('\n');
        }
        if (!signature.toString().equals(homeLiveKey)) {
            homeLiveKey = signature.toString();
            homeLiveContent.removeAllViews();
            if (shelf.isEmpty()) {
                homeLiveContent.addView(homeSpotlight(null, null, now));
                addHomeCategories(homeLiveContent);
            } else {
                Channel featured = campaign == null ? shelf.get(0) : campaign;
                if (campaign == null) for (Channel channel : shelf) if (programAt(channel, now) != null) { featured = channel; break; }
                Channel selected = featured;
                JSONObject current = programAt(selected, now);
                homeLiveContent.addView(homeSpotlight(selected, current, now));
                addHomeCategories(homeLiveContent);
                boolean popular = false;
                for (Channel channel : shelf) popular |= channel.homeScore > 0;
                String heading = popular ? "The Community Is Watching" : "Discover Live TV";
                if (tvTheme) {
                    addGap(homeLiveContent, 3);
                    addTvShelfHeading(homeLiveContent, heading, "all-live", () -> openPage(Page.LIVE));
                } else homeLiveContent.addView(sectionTitle(heading, "#5AEFFF"));
                LinearLayout cards = new LinearLayout(this);
                for (Channel channel : shelf) cards.addView(homeProgramCard(channel, programAt(channel, now), now));
                addHorizontalStrip(homeLiveContent, cards);
            }
        }
        loadHomeDiscovery();
        if (homeCinemaContent.getChildCount() == 0) paintHomeCinema();
        renderHomePersonal();
        bindHomeFeedback(homeLiveContent);
        linkHomeFocus();
        bookmark.restore();
    }

    private void renderHomePersonal() {
        if (homePersonalContent == null) return;
        List<JSONObject> resumes = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        StringBuilder signature = new StringBuilder();
        JSONArray history = movieHistory();
        for (int index = 0; index < history.length() && resumes.size() < 4; index++) {
            JSONObject entry = history.optJSONObject(index);
            if (entry != null && !entry.optString("url").isEmpty() && !entry.optString("title").trim().isEmpty()
                    && entry.optLong("position") > 0 && seen.add(movieFromHistory(entry).releaseKey())) {
                resumes.add(entry);
                signature.append(entry.optString("url")).append('@').append(entry.optLong("position")).append('\n');
            }
        }
        String key = signature.toString();
        if (key.equals(homePersonalKey)) return;
        homePersonalKey = key;
        homePersonalContent.removeAllViews();
        homePersonalContent.setVisibility(resumes.isEmpty() ? View.GONE : View.VISIBLE);
        if (resumes.isEmpty()) return;
        if (tvTheme) addTvShelfHeading(homePersonalContent, "Continue Watching", "all-resume", () -> openPage(Page.CONTINUE));
        else homePersonalContent.addView(sectionTitle("CONTINUE WATCHING", "#F0A7FF"));
        LinearLayout cards = new LinearLayout(this);
        for (JSONObject entry : resumes) {
            VaultItem movie = movieFromHistory(entry);
            long position = entry.optLong("position");
            LinearLayout card = new LinearLayout(this);
            card.setGravity(Gravity.CENTER_VERTICAL);
            card.setBackground(tvTheme ? tvSurface(false) : phonePanel(false, 8));
            card.setClipToOutline(true);
            card.setFocusable(true);
            card.setContentDescription("Continue watching " + movie.title);
            card.setOnFocusChangeListener((view, focused) -> card.setBackground(tvTheme ? tvSurface(focused) : phonePanel(focused, 8)));
            card.setOnClickListener(view -> playMovie(movie, position));
            ImageView art = new ImageView(this);
            art.setScaleType(ImageView.ScaleType.CENTER_CROP);
            art.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            card.addView(art, new LinearLayout.LayoutParams(dp(68), -1));
            LinearLayout copy = new LinearLayout(this);
            copy.setOrientation(LinearLayout.VERTICAL);
            copy.setPadding(dp(7), 0, dp(6), 0);
            TextView title = text(movie.title, 13, true);
            title.setMaxLines(1);
            title.setEllipsize(TextUtils.TruncateAt.END);
            copy.addView(title);
            copy.addView(text("Resume at " + elapsedTime(position), 11, false));
            card.addView(copy, new LinearLayout.LayoutParams(0, -2, 1));
            LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(dp(phonePortrait ? 188 : 212), dp(55));
            size.setMarginEnd(dp(7));
            cards.addView(card, size);
            if (!movie.poster.isEmpty() || !movie.fullPoster.isEmpty()) {
                movieCoverLoader.execute(() -> updatePoster(moviePoster(movie), art));
            }
        }
        addHorizontalStrip(homePersonalContent, cards);
    }

    private View homeSpotlight(Channel channel, JSONObject program, long now) {
        FrameLayout hero = new FrameLayout(this);
        hero.setBackground(surface(new int[]{color("#0C1925"), color("#11162B")}, color("#24CFEF"), 1, 10));
        hero.setClipToOutline(true);
        int displayHeight = getResources().getConfiguration().screenHeightDp;
        int minimumHeight = tvTheme ? 185
                : phonePortrait ? 195 : phoneLayout ? 150 : 180;
        hero.setMinimumHeight(dp(minimumHeight));
        if (phonePortrait) hero.setLayoutParams(new LinearLayout.LayoutParams(-1, dp(220)));
        else if (tvTheme) hero.setLayoutParams(new LinearLayout.LayoutParams(-1, dp(minimumHeight)));
        String art = program != null && !program.optString("backdrop_url").isEmpty()
                ? program.optString("backdrop_url") : channel == null ? "" : channelArtwork(channel, program);
        if (!art.isEmpty()) {
            ImageView artwork = new ImageView(this);
            artwork.setScaleType(ImageView.ScaleType.CENTER_CROP);
            artwork.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            int width = getResources().getConfiguration().screenWidthDp;
            hero.addView(artwork, new FrameLayout.LayoutParams(phonePortrait ? -1
                    : dp(tvTheme ? width * 64 / 100 : width / 2), -1, Gravity.END));
            posterLoader.execute(() -> updatePoster(posterBitmap(art, true), artwork));
        }
        View shade = new View(this);
        shade.setBackground(new GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT, tvTheme
                ? new int[]{color("#FF081320"), color("#D1081320"), color("#35081320"), color("#00081320")}
                : new int[]{color("#FF080E1C"), color(phonePortrait ? "#DB080E1C" : "#D4080E1C"), color("#18080E1C")}));
        hero.addView(shade, new FrameLayout.LayoutParams(-1, -1));
        LinearLayout copy = panel();
        copy.setBackground(null);
        copy.setGravity(Gravity.CENTER_VERTICAL);
        copy.setMinimumHeight(dp(minimumHeight));
        copy.setPadding(dp(tvTheme ? 23 : 12), dp(6), dp(12), dp(6));
        if (channel != null) {
            TextView live = sectionTitle(channel == homeCampaignChannel(now) ? "CHRISTMAS SPOTLIGHT · LIVE" : "LIVE NOW · COMMUNITY TV", "#F352E8");
            if (tvTheme) live.setTextSize(11);
            if (tvTheme) {
                live.setBackground(surface(new int[]{color("#492044"), color("#211426")}, color("#F03BDB"), 1, 5));
                live.setPadding(dp(7), dp(2), dp(7), dp(2));
                copy.addView(live, new LinearLayout.LayoutParams(-2, -2));
                addGap(copy, 5);
            } else {
                live.setPadding(0, 0, 0, dp(3));
                copy.addView(live);
            }
        }
        String headline = program != null ? shortProgramTitle(program.optString("title", channel.name))
                : channel == null ? "Live TV" : channel.name;
        TextView title = text(headline, tvTheme ? 27 : phonePortrait ? 21 : 27, true);
        title.setTypeface(Typeface.create("sans-serif-condensed", Typeface.BOLD_ITALIC));
        title.setPadding(0, 0, 0, 0);
        title.setMaxLines(2);
        title.setEllipsize(TextUtils.TruncateAt.END);
        copy.addView(title);
        TextView caption = text(channel == null ? "No channels are online right now." : channel.name + "  •  CH " + channel.number,
                13, true);
        if (tvTheme) caption.setTextColor(color("#B7CBE4"));
        caption.setPadding(0, dp(2), 0, 0);
        copy.addView(caption);
        TextView summary = text(channel != null && channel == homeCampaignChannel(now)
                ? "Holiday movies and specials. A little Christmas magic, live."
                : program == null ? "Find your next favorite on ChannelForge."
                : program.optString("summary", "Tune in with the community."), phonePortrait ? 11 : 12, false);
        summary.setTextColor(color("#CDD9E8"));
        summary.setMaxLines(tvTheme ? 1 : 2);
        summary.setEllipsize(TextUtils.TruncateAt.END);
        summary.setPadding(0, dp(4), 0, dp(3));
        copy.addView(summary);
        addHomeProgress(copy, program, now);
        LinearLayout actions = new LinearLayout(this);
        if (channel != null) guideControl(actions, tvTheme ? "▶ Watch Live" : "▶ WATCH LIVE", "home-watch", () -> play(channel), null);
        guideControl(actions, channel == null ? "Open Guide" : "ⓘ More Info", "home-guide", () -> {
            if (channel == null) { openPage(Page.LIVE); return; }
            new AlertDialog.Builder(this).setTitle(program == null ? channel.name : program.optString("title", channel.name))
                    .setMessage(program == null ? channel.name : program.optString("summary", channel.name))
                    .setPositiveButton("Watch Live", (dialog,which) -> play(channel))
                    .setNeutralButton("Open Guide", (dialog,which) -> openPage(Page.LIVE))
                    .setNegativeButton("Close", null).show();
        }, null);
        copy.addView(actions);
        if (tvTheme) for (int index=0;index<actions.getChildCount();index++) {
            TextView button = (TextView) actions.getChildAt(index);
            button.setMinHeight(dp(30));button.setTextSize(13);
        }
        int copyWidth = tvTheme ? dp(Math.min(465, Math.max(279, tvShelfWidth() * 57 / 100))) : -1;
        hero.addView(copy, new FrameLayout.LayoutParams(copyWidth, -2, Gravity.CENTER_VERTICAL | Gravity.START));
        if (tvTheme) {
            View outline = new View(this);
            outline.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            outline.setBackground(surface(new int[]{Color.TRANSPARENT, Color.TRANSPARENT}, color("#30DAEF"), 2, 10));
            hero.addView(outline, new FrameLayout.LayoutParams(-1, -1));
        }
        return hero;
    }

    private int tvShelfWidth() {
        return getResources().getConfiguration().screenWidthDp
                - Math.round(navigationWidth / getResources().getDisplayMetrics().density) - 35;
    }

    private View homeProgramCard(Channel channel, JSONObject program, long now) {
        FrameLayout card = new FrameLayout(this);
        card.setTag("home-channel:" + channel.url);
        card.setPadding(dp(2),dp(2),dp(2),dp(2));
        int width = tvTheme ? Math.max(124, (tvShelfWidth()-32)/5) : phonePortrait ? 154 : 190;
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(dp(width),dp(width*62/100));
        layout.setMarginEnd(dp(8));
        card.setLayoutParams(layout);
        card.setFocusable(true);
        card.setContentDescription("Watch live: " + channel.name);
        card.setBackground(phonePanel(false,8));
        card.setClipToOutline(true);
        card.setOnFocusChangeListener((view,focused) -> card.setBackground(phonePanel(focused,8)));
        card.setOnClickListener(view -> play(channel));
        ImageView artwork = new ImageView(this);
        artwork.setScaleType(ImageView.ScaleType.CENTER_CROP);
        artwork.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        card.addView(artwork,new FrameLayout.LayoutParams(-1,-1));
        String art = channelArtwork(channel,program);
        if (!art.isEmpty()) posterLoader.execute(() -> loadPoster(art,artwork));
        LinearLayout copy = new LinearLayout(this);
        copy.setOrientation(LinearLayout.VERTICAL);
        copy.setPadding(dp(8),dp(20),dp(8),dp(5));
        copy.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{Color.TRANSPARENT,color("#E6081220"),color("#FF081220")}));
        TextView title = text(program == null ? channel.name : shortProgramTitle(program.optString("title",channel.name)),13,true);
        title.setSingleLine(true); title.setEllipsize(TextUtils.TruncateAt.END);
        title.setPadding(0,0,0,0);
        copy.addView(title);
        TextView station = text(channel.name + " · CH " + channel.number,10,false);
        station.setTextColor(color("#C1D4E9")); station.setSingleLine(true); station.setEllipsize(TextUtils.TruncateAt.END);
        station.setPadding(0,0,0,0);
        copy.addView(station);
        addHomeProgress(copy,program,now);
        card.addView(copy,new FrameLayout.LayoutParams(-1,-2,Gravity.BOTTOM));
        TextView play = text("▶",13,true);
        play.setPadding(0,0,0,0);
        play.setGravity(Gravity.CENTER);
        play.setBackground(phonePanel(false,20));
        FrameLayout.LayoutParams badge = new FrameLayout.LayoutParams(dp(25),dp(25),Gravity.END|Gravity.TOP);
        badge.setMargins(0,dp(6),dp(6),0);
        card.addView(play,badge);
        return card;
    }

    private void addHomeProgress(LinearLayout copy, JSONObject program, long now) {
        if (program == null) return;
        long start = guideTimeMillis(program, "start");
        long duration = guideTimeMillis(program, "stop") - start;
        if (duration <= 0) return;
        ProgressBar progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(1000);
        progress.setProgress((int) Math.min(1000, Math.max(0, 1000 * (now - start) / duration)));
        progress.setContentDescription("Program progress");
        progress.setProgressTintList(android.content.res.ColorStateList.valueOf(color("#F23BD9")));
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(-1, dp(6));
        size.setMargins(dp(4), dp(4), dp(6), dp(7));
        copy.addView(progress, size);
    }

    private String channelArtwork(Channel channel, JSONObject program) {
        if (program != null) {
            for (String key : new String[]{"thumbnail_url", "backdrop_url", "series_poster_url", "poster_url"}) {
                String address = program.optString(key);
                if (!address.isEmpty()) return address;
            }
        }
        return channel.logo;
    }

    private void paintHomeCinema() {
        boolean popular = false;
        for (VaultItem item : homePopularMovies) popular |= item.homeScore > 0;
        paintHomeMovieShelf(homePopularContent,homePopularMovies,popular ? "Popular in Rewind" : "Discover a Movie","home-discover");
        paintHomeMovieShelf(homeCinemaContent,homeCinemaMovies,"Recently Added to Rewind","home-cinema");
    }

    private void linkHomeFocus() {
        if (!tvTheme || activePage != Page.HOME || homeLiveContent == null) return;
        List<List<View>> rows = new ArrayList<>();
        if (homeLiveContent.getChildCount()>0) {
            ArrayList<View> hero = homeLiveContent.getChildAt(0).getFocusables(View.FOCUS_FORWARD);
            if (!hero.isEmpty()) rows.add(hero);
        }
        for (LinearLayout section : new LinearLayout[]{homeLiveContent,homePopularContent,homeCinemaContent,homePersonalContent}) {
            if (section == null || section.getVisibility()!=View.VISIBLE) continue;
            View all = null;
            for (int index=0;index<section.getChildCount();index++) {
                View child = section.getChildAt(index);
                if (child instanceof HorizontalScrollView) {
                    ArrayList<View> controls = child.getFocusables(View.FOCUS_FORWARD);
                    controls.remove(child);
                    if (!controls.isEmpty()) {
                        if (all != null) { controls.add(all);all=null; }
                        rows.add(controls);
                    }
                } else if (child instanceof LinearLayout) {
                    ArrayList<View> controls = child.getFocusables(View.FOCUS_FORWARD);
                    if (controls.size()==1) all=controls.get(0);
                }
            }
        }
        for (List<View> row : rows) for (View button : row) if (button.getId()==View.NO_ID) button.setId(View.generateViewId());
        for (int row=0;row<rows.size();row++) for (int col=0;col<rows.get(row).size();col++) {
            View button=rows.get(row).get(col);
            button.setNextFocusLeftId(col==0 ? navButtons.get(Page.HOME).getId() : rows.get(row).get(col-1).getId());
            button.setNextFocusRightId(rows.get(row).get(Math.min(col+1,rows.get(row).size()-1)).getId());
            button.setNextFocusUpId(row==0 ? navButtons.get(Page.HOME).getId() : rows.get(row-1).get(Math.min(col,rows.get(row-1).size()-1)).getId());
            button.setNextFocusDownId(row==rows.size()-1 ? button.getId() : rows.get(row+1).get(Math.min(col,rows.get(row+1).size()-1)).getId());
        }
    }

    private void bindHomeFeedback(View view) {
        if (view.isClickable() && homeFeedbackBound.add(view)) {
            if (Build.VERSION.SDK_INT >= 23) {
                GradientDrawable mask = surface(new int[]{Color.WHITE,Color.WHITE},0,0,8);
                view.setForeground(new android.graphics.drawable.RippleDrawable(
                        android.content.res.ColorStateList.valueOf(color("#6658F0FF")),null,mask));
            }
            view.setOnHoverListener((target,event) -> {
                boolean hover = event.getAction() != android.view.MotionEvent.ACTION_HOVER_EXIT;
                View.OnFocusChangeListener paint = target.getOnFocusChangeListener();
                if (paint != null) paint.onFocusChange(target, hover || target.hasFocus());
                return false;
            });
            view.setOnTouchListener((target,event) -> {
                int action = event.getActionMasked();
                if (action == android.view.MotionEvent.ACTION_DOWN) target.setAlpha(.8f);
                else if (action == android.view.MotionEvent.ACTION_UP || action == android.view.MotionEvent.ACTION_CANCEL) target.setAlpha(1f);
                return false;
            });
        }
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int index=0;index<group.getChildCount();index++) bindHomeFeedback(group.getChildAt(index));
        }
    }

    private void paintHomeMovieShelf(LinearLayout homeCinemaContent, List<VaultItem> homeCinemaMovies, String heading, String shelfTag) {
        if (homeCinemaContent == null) return;
        homeCinemaContent.setVisibility(homeCinemaMovies.isEmpty() ? View.GONE : View.VISIBLE);
        FocusBookmark bookmark = new FocusBookmark(homeCinemaContent);
        homeCinemaContent.removeAllViews();
        if (tvTheme) addTvShelfHeading(homeCinemaContent, heading, shelfTag, () -> openPage(Page.CINEMA));
        else homeCinemaContent.addView(sectionTitle(heading, "#F0A7FF"));
        LinearLayout row = new LinearLayout(this);
        int available = getResources().getConfiguration().screenWidthDp - (phonePortrait ? 52
                : (int) (navigationWidth / getResources().getDisplayMetrics().density) + 64);
        int cardWidth = tvTheme ? Math.max(124, (tvShelfWidth()-32)/5) : phonePortrait ? 154 : Math.max(150,(available-35)/5);
        for (VaultItem item : homeCinemaMovies) {
            FrameLayout card = new FrameLayout(this);
            card.setTag(shelfTag + ":" + item.url);
            card.setFocusable(true);
            card.setClipToOutline(true);
            card.setBackground(surface(new int[]{color("#332343"), color("#141828")}, color("#D7A967"), 1, 7));
            card.setPadding(dp(1), dp(1), dp(1), dp(1));
            card.setContentDescription(item.year.isEmpty() ? item.title : item.title + ", " + item.year);
            String initial = item.title.isEmpty() ? "" : new String(Character.toChars(item.title.codePointAt(0)));
            TextView placeholder = text(initial, 20, true);
            placeholder.setTextColor(color("#BEA5D5"));
            placeholder.setGravity(Gravity.CENTER);
            placeholder.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            card.addView(placeholder, new FrameLayout.LayoutParams(-1, -1));
            ImageView poster = new ImageView(this);
            poster.setScaleType(ImageView.ScaleType.CENTER_CROP);
            poster.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            card.addView(poster, new FrameLayout.LayoutParams(-1, -1));
            LinearLayout label = new LinearLayout(this);
            label.setGravity(Gravity.BOTTOM);
            label.setPadding(dp(4), dp(5), dp(4), dp(3));
            label.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
            label.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                    new int[]{Color.TRANSPARENT, color("#CF080A14")}));
            TextView title = text(item.title, 12, true);
            title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
            title.setTextColor(Color.WHITE);
            title.setBackgroundColor(Color.TRANSPARENT);
            title.setPadding(dp(4), dp(2), dp(4), dp(2));
            title.setSingleLine(true);
            title.setEllipsize(TextUtils.TruncateAt.END);
            label.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
            TextView format = text(item.year.isEmpty() ? "VHS" : item.year, 10, true);
            format.setTextColor(color("#FFE1A8"));
            format.setPadding(dp(3), dp(1), dp(3), dp(1));
            format.setBackground(surface(new int[]{color("#17111D"), color("#17111D")}, color("#D7A967"), 1, 3));
            LinearLayout.LayoutParams badge = new LinearLayout.LayoutParams(-2, -2);
            badge.setMarginStart(dp(4));
            label.addView(format, badge);
            card.addView(label, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM));
            card.setOnFocusChangeListener((view, focused) -> {
                title.setTextColor(color(focused ? "#75F5FF" : "#FFFFFF"));
                card.setBackground(surface(new int[]{color("#251D25"), color("#141828")},
                        color(focused ? "#65F0FF" : "#D7A967"), focused ? 2 : 1, 7));
            });
            card.setOnClickListener(view -> showPhoneMovieDetails(item));
            LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(dp(cardWidth), dp(cardWidth * 62 / 100));
            size.setMarginEnd(dp(7));
            row.addView(card, size);
            if (!item.poster.isEmpty() || !item.fullPoster.isEmpty() || !item.backdrop.isEmpty()) movieCoverLoader.execute(() -> {
                Bitmap backdrop = posterBitmap(item.backdrop.replace("size=backdrop","size=poster"));
                Bitmap cover = backdrop == null ? moviePoster(item) : backdrop;
                Bitmap image = cover == null ? moviePoster(item) : cover;
                if (image != null) runOnUiThread(() -> {
                    if (poster.getParent() == card) {
                        placeholder.setVisibility(View.GONE);
                        poster.setScaleType(image.getHeight() > image.getWidth()
                                ? ImageView.ScaleType.FIT_CENTER : ImageView.ScaleType.CENTER_CROP);
                        poster.setImageBitmap(image);
                    }
                });
            });
        }
        if (row.getChildCount() > 0) addHorizontalStrip(homeCinemaContent, row);
        bindHomeFeedback(homeCinemaContent);
        linkHomeFocus();

        bookmark.restore();
    }

    private View navigationGlyph(Page page, boolean purple) {
        View icon = new View(this) {
            private final android.graphics.Paint ink = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            private final android.graphics.Path path = new android.graphics.Path();

            @Override protected void onDraw(android.graphics.Canvas canvas) {
                float unit = Math.min(getWidth(), getHeight()) / 32f;
                canvas.save();
                canvas.translate((getWidth() - unit * 32) / 2, (getHeight() - unit * 32) / 2);
                canvas.scale(unit, unit);
                ink.setColor(color(purple ? "#F085FF" : "#4BECFF"));
                ink.setStyle(android.graphics.Paint.Style.STROKE);
                ink.setStrokeJoin(android.graphics.Paint.Join.ROUND);
                ink.setStrokeCap(android.graphics.Paint.Cap.ROUND);
                ink.setStrokeWidth(2.1f);
                if (page == Page.CINEMA) {
                    canvas.drawCircle(15, 15, 11, ink);
                    for (int i = 0; i < 5; i++) {
                        canvas.save();
                        canvas.rotate(72 * i, 15, 15);
                        canvas.drawCircle(15, 9, 2f, ink);
                        canvas.restore();
                    }
                    canvas.drawLine(15, 26, 29, 26, ink);
                } else if (page == Page.FAVORITES) {
                    path.reset();
                    for (int i = 0; i < 10; i++) {
                        double angle = i * Math.PI / 5 - Math.PI / 2;
                        float radius = i % 2 == 0 ? 12 : 5.5f;
                        float x = 16 + radius * (float) Math.cos(angle), y = 16 + radius * (float) Math.sin(angle);
                        if (i == 0) path.moveTo(x, y);
                        else path.lineTo(x, y);
                    }
                    path.close();
                    canvas.drawPath(path, ink);
                } else {
                    if (page == Page.LIVE) {
                        canvas.drawRoundRect(3, 10, 29, 29, 3, 3, ink);
                        canvas.drawLine(16, 10, 11, 4, ink);
                        canvas.drawLine(16, 10, 22, 4, ink);
                    }
                    path.reset();
                    if (page == Page.LIVE) {
                        path.moveTo(13, 15); path.lineTo(21, 19.5f); path.lineTo(13, 24);
                    } else {
                        path.moveTo(9, 5); path.lineTo(26, 16); path.lineTo(9, 27);
                    }
                    path.close();
                    canvas.drawPath(path, ink);
                }
                canvas.restore();
            }
        };
        icon.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return icon;
    }

    private View homeTile(String symbol, String title, String subtitle, Runnable action) {
        LinearLayout tile = new LinearLayout(this);
        tile.setGravity(Gravity.CENTER_VERTICAL);
        tile.setPadding(dp(6), dp(5), dp(5), dp(5));
        tile.setFocusable(true);
        tile.setContentDescription(title);
        applyTileFocus(tile, false);
        tile.setOnFocusChangeListener((view, focused) -> applyTileFocus(view, focused));
        TextView icon = text(symbol, 25, true);
        icon.setTextColor(color("#48ECFF"));
        tile.addView(icon);
        LinearLayout labels = new LinearLayout(this);
        labels.setOrientation(LinearLayout.VERTICAL);
        labels.addView(text(title, 16, true));
        labels.addView(text(subtitle, 11, false));
        tile.addView(labels, new LinearLayout.LayoutParams(0, -2, 1));
        tile.setOnClickListener(view -> action.run());
        return tile;
    }

    private void applyTileFocus(View tile, boolean focused) {
        tile.setBackground(tvTheme ? tvSurface(focused)
                : surface(new int[]{color(focused ? "#3D1C62" : "#0D324D"), color("#16132D")},
                color(focused ? "#FA6FE7" : "#42DDF5"), focused ? 2 : 1, 9));
    }

    private void showContinueWatching() {
        JSONArray history = movieHistory();
        List<View> cards = new ArrayList<>();
        for (int index = 0; index < history.length(); index++) {
            JSONObject entry = history.optJSONObject(index);
            if (entry == null) continue;
            VaultItem movie = movieFromHistory(entry);
            long position = entry.optLong("position");
            if (!movie.url.isEmpty() && !movie.title.trim().isEmpty() && position > 0) {
                String artwork = movie.backdrop.isEmpty() ? movie.fullPoster : movie.backdrop;
                cards.add(collectionCard(movie.title, "Resume at " + elapsedTime(position), artwork,
                        movie.poster, () -> showResumeChoices(movie, position)));
            }
        }
        showCollection(cards, "No unfinished movies yet.");
    }

    private void showCollection(List<View> cards, String emptyMessage) {
        if (cards.isEmpty()) {
            auxiliaryPage.addView(text(emptyMessage, 13, false));
            return;
        }
        if (!tvTheme) {
            for (View card : cards) auxiliaryPage.addView(card);
            return;
        }
        int columns = tvShelfWidth() >= 700 ? 3 : 2;
        for (int index = 0; index < cards.size(); index += columns) {
            LinearLayout row = new LinearLayout(this);
            for (int slot = 0; slot < columns; slot++) {
                LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(0, dp(70), 1f);
                size.setMargins(0, 0, dp(7), dp(7));
                row.addView(index + slot < cards.size() ? cards.get(index + slot) : new Space(this), size);
            }
            auxiliaryPage.addView(row);
        }
    }

    private View collectionCard(String title, String caption, String artwork, String fallback, Runnable action) {
        LinearLayout card = new LinearLayout(this);
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setFocusable(true);
        card.setContentDescription(title + ", " + caption);
        card.setBackground(tvTheme ? tvSurface(false) : phonePanel(false, 8));
        card.setClipToOutline(true);
        card.setOnFocusChangeListener((view, focused) -> card.setBackground(tvTheme ? tvSurface(focused) : phonePanel(focused, 8)));
        card.setOnClickListener(view -> action.run());
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(-1, dp(tvTheme ? 70 : 57));
        size.bottomMargin = dp(6);
        card.setLayoutParams(size);
        ImageView image = new ImageView(this);
        image.setScaleType(ImageView.ScaleType.CENTER_CROP);
        image.setBackgroundColor(color("#19283B"));
        image.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        card.addView(image, new LinearLayout.LayoutParams(dp(phonePortrait ? 93 : 110), -1));
        LinearLayout copy = new LinearLayout(this);
        copy.setOrientation(LinearLayout.VERTICAL);
        copy.setPadding(dp(10), dp(3), dp(7), dp(3));
        TextView primary = text(title, 15, true);
        TextView secondary = text(caption, 12, false);
        secondary.setTextColor(color("#A5C1DA"));
        for (TextView line : new TextView[]{primary, secondary}) {
            line.setPadding(0, 0, 0, 0);
            line.setSingleLine(true);
            line.setEllipsize(TextUtils.TruncateAt.END);
            copy.addView(line);
        }
        card.addView(copy, new LinearLayout.LayoutParams(0, -2, 1));
        if (!artwork.isEmpty() || !fallback.isEmpty()) movieCoverLoader.execute(() -> {
            Bitmap loaded = posterBitmap(artwork);
            updatePoster(loaded == null && !fallback.equals(artwork) ? posterBitmap(fallback) : loaded, image);
        });
        return card;
    }

    private VaultItem movieFromHistory(JSONObject entry) {
        VaultItem movie = new VaultItem(entry.optString("title"), entry.optString("year"), "",
                entry.optString("poster"), entry.optString("fullPoster"), entry.optString("url"));
        movie.id = entry.optString("id");
        movie.backdrop = entry.optString("backdrop");
        movie.studioId = entry.optString("studioId");
        return movie;
    }

    private void showResumeChoices(VaultItem movie, long position) {
        new AlertDialog.Builder(this).setTitle(movie.title).setMessage("Resume at " + elapsedTime(position))
                .setPositiveButton("Continue watching", (box, button) -> playMovie(movie, position))
                .setNeutralButton("Remove from watch list", (box, button) -> {
                    saveMovieHistory(movie, null);
                    auxiliaryPage.removeAllViews();
                    auxiliaryPage.addView(sectionTitle("CONTINUE WATCHING", "#63EFFF"));
                    showContinueWatching();
                    if (!auxiliaryPage.requestFocus()) navButtons.get(Page.CONTINUE).requestFocus();
                }).setNegativeButton("Cancel", null).show();
    }

    private JSONArray movieHistory() {
        SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        try {
            String saved = prefs.getString("movie_history", "");
            if (!saved.isEmpty()) return new JSONArray(saved);
            String legacy = prefs.getString("continue_movie", "");
            if (!legacy.isEmpty()) return new JSONArray().put(new JSONObject(legacy));
        } catch (JSONException ignored) { }
        return new JSONArray();
    }

    private void rememberMovie() {
        if (activeMovie == null) return;
        long position = firstFrameMs < 0 ? resumePosition : player.getCurrentPosition();
        if (!movieFinished && position <= 0) return;
        try {
            JSONObject entry = null;
            if (!movieFinished) {
                entry = new JSONObject();
                entry.put("title", activeMovie.title).put("id", activeMovie.id).put("year", activeMovie.year)
                        .put("studioId", activeMovie.studioId)
                        .put("poster", activeMovie.poster).put("fullPoster", activeMovie.fullPoster).put("backdrop", activeMovie.backdrop)
                        .put("url", activeMovie.url).put("position", position);
            }
            saveMovieHistory(activeMovie, entry);
        } catch (JSONException ignored) { }
    }

    private void saveMovieHistory(VaultItem movie, JSONObject entry) {
        JSONArray updated = new JSONArray();
        if (entry != null) updated.put(entry);
        JSONArray previous = movieHistory();
        for (int index = 0; index < previous.length() && updated.length() < 20; index++) {
            JSONObject saved = previous.optJSONObject(index);
            if (saved == null || movie.url.equals(saved.optString("url"))) continue;
            if (!movie.id.isEmpty() && !movie.studioId.isEmpty()
                    && movie.id.equals(saved.optString("id")) && movie.studioId.equals(saved.optString("studioId"))) continue;
            updated.put(saved);
        }
        getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString("movie_history", updated.toString())
                .remove("continue_movie").apply();
    }

    private String favoriteKey(Channel channel) {
        return channel.id.isEmpty() ? channel.studio + Uri.parse(channel.url).getPath()
                : channel.studioId + "/" + channel.id;
    }

    private boolean isFavorite(Channel channel) {
        Set<String> saved = getSharedPreferences(PREFS, MODE_PRIVATE).getStringSet("favorite_channels", Collections.emptySet());
        return saved.contains(favoriteKey(channel)) || saved.contains(channel.studio + Uri.parse(channel.url).getPath());
    }

    private void toggleFavorite(Channel channel, TextView button) {
        SharedPreferences preferences = getSharedPreferences(PREFS, MODE_PRIVATE);
        Set<String> saved = new HashSet<>(preferences.getStringSet("favorite_channels", Collections.emptySet()));
        String key = favoriteKey(channel);
        boolean removed = saved.remove(key);
        removed |= saved.remove(channel.studio + Uri.parse(channel.url).getPath());
        boolean added = !removed;
        if (added) saved.add(key);
        preferences.edit().putStringSet("favorite_channels", saved).apply();
        button.setText(added ? "★" : "☆");
        button.setContentDescription((added ? "Remove from favorites: " : "Add to favorites: ") + channel.name);
    }

    private void loadMoviePage(Creator creator, int offset) {
        if (moviePageLoading) return;
        moviePageLoading = true;
        int movieLoad = ++movieRequest;
        final String decade = movieDecade, query = movieSearch, genre = movieGenre, rating = movieRating;
        final boolean kidsOnly = movieKidsOnly;
        if (moreMovies != null) moreMovies.setText("LOADING MOVIES…");
        movieCatalogLoader.execute(() -> {
            try {
                JSONObject page = new JSONObject();
                if (!creator.vault.isEmpty()) {
                    String address = Uri.parse(creator.vault).buildUpon()
                            .appendQueryParameter("sort", "title").appendQueryParameter("q", query)
                            .appendQueryParameter("decade", decade).appendQueryParameter("genre", genre)
                            .appendQueryParameter("rating", rating)
                            .appendQueryParameter("kids_only", kidsOnly ? "1" : "0")
                            .appendQueryParameter("limit", String.valueOf(MOVIE_PAGE_SIZE))
                            .appendQueryParameter("offset", String.valueOf(offset)).build().toString();
                    page = new JSONObject(get(address));
                }
                List<VaultItem> matchingMovies = creator.vault.isEmpty() ? Collections.emptyList() : parseVault(page, kidsOnly);
                int cursor = offset;
                for (int skipped = 0; kidsOnly && matchingMovies.isEmpty() && !page.has("movie_filters_version") && skipped < 3; skipped++) {
                    int next = page.optInt("next_offset", -1);
                    if (next <= cursor) break;
                    cursor = next;
                    String address = Uri.parse(creator.vault).buildUpon().appendQueryParameter("sort", "title")
                            .appendQueryParameter("q", query).appendQueryParameter("decade", decade)
                            .appendQueryParameter("genre", genre).appendQueryParameter("rating", rating)
                            .appendQueryParameter("kids_only", "1").appendQueryParameter("limit", String.valueOf(MOVIE_PAGE_SIZE))
                            .appendQueryParameter("offset", String.valueOf(cursor)).build().toString();
                    page = new JSONObject(get(address));
                    matchingMovies = parseVault(page, true);
                }
                final List<VaultItem> movies = matchingMovies;
                for (VaultItem movie : movies) movie.studioId = creator.id;
                int followingOffset = page.optInt("next_offset", -1);
                final JSONArray genres = page.optJSONArray("genres"), ratings = page.optJSONArray("ratings");
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed() || movieLoad != movieRequest) return;
                    moviePageLoading = false;
                    movieShelfLoaded = true;
                    nextMovieOffset = followingOffset > offset ? followingOffset : -1;
                    if (offset == 0) {
                        movieGenres = genres;
                        movieRatings = ratings;
                        vaultItems.clear();
                        vaultItems.addAll(movies);
                        renderMovies(creator);
                    } else {
                        Set<String> known = new HashSet<>();
                        for (VaultItem item : vaultItems) known.add(item.releaseKey());
                        for (VaultItem item : movies) if (known.add(item.releaseKey())) vaultItems.add(item);
                        updateStudioStatus(creator.name);
                        growMovieShelf(creator);
                    }
                });
            } catch (Exception unavailable) {
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed() || movieLoad != movieRequest) return;
                    moviePageLoading = false;
                    if (moreMovies != null) {
                        moreMovies.setText("RETRY MORE MOVIES");
                    } else {
                        status.setText("●  " + creator.name + "  •  " + channels.size()
                                + " LIVE CHANNELS  •  MOVIE CATALOG TIMED OUT");
                        movieRail.removeAllViews();
                        movieRail.addView(sectionTitle("REWIND CINEMA", "#FF48C8"));
                        TextView retry = focusButton("RETRY MOVIE CATALOG");
                        retry.setOnClickListener(v -> loadMoviePage(creator, 0));
                        movieRail.addView(retry);
                    }
                });
            }
        });
    }

    private boolean prohibitedAdultMedia(JSONObject item) {
        String rating = item.optString("content_rating", item.optString("OfficialRating", item.optString("channel_rating")))
                .trim().toUpperCase(java.util.Locale.ROOT).replaceFirst("^(?:US|USA|MPAA)[: -]+", "");
        if (java.util.Arrays.asList("X", "XX", "XXX", "X-RATED", "XXX-RATED", "R18", "18XXX", "PORN", "PORNOGRAPHIC").contains(rating)) return true;
        for (String flag : new String[]{"is_adult", "adult", "IsAdult", "pornographic"}) if (Boolean.TRUE.equals(item.opt(flag))) return true;
        java.util.List<String> explicit = java.util.Arrays.asList("porn", "pornography", "pornographic", "adult entertainment", "hardcore pornography", "hentai");
        for (String field : new String[]{"genres", "tags", "program_tags"}) {
            Object values = item.opt(field);
            if (values instanceof String && explicit.contains(((String) values).trim().toLowerCase(java.util.Locale.ROOT))) return true;
            if (values instanceof JSONArray) for (int i = 0; i < ((JSONArray) values).length(); i++)
                if (explicit.contains(((JSONArray) values).optString(i).trim().toLowerCase(java.util.Locale.ROOT))) return true;
        }
        return false;
    }

    private List<Channel> parseOnlineChannels(String payload, String guideUrl) throws JSONException {
        List<Channel> result = new ArrayList<>();
        JSONObject catalog = new JSONObject(payload);
        JSONArray entries = catalog.getJSONArray("channels");
        for (int i = 0; i < entries.length(); i++) {
            JSONObject entry = entries.getJSONObject(i);
            if (prohibitedAdultMedia(entry)) continue;
            JSONArray programs = entry.optJSONArray("programs");
            boolean prohibited = false;
            if (programs != null) for (int j = 0; j < programs.length(); j++)
                if (programs.optJSONObject(j) != null && prohibitedAdultMedia(programs.optJSONObject(j))) { prohibited = true; break; }
            if (prohibited) continue;
            String availability = entry.optString("state", entry.optBoolean("online", true) ? "broadcasting" : "offline");
            if (entry.has("stream_url") && entry.optBoolean("online", true)
                    && !"offline".equals(availability) && !"reconnecting".equals(availability)) {
                String address = studioMediaAddress(entry.getString("stream_url"), guideUrl);
                if (address.isEmpty()) continue;
                Channel channel = new Channel(entry.getString("name"), address);
                channel.id = entry.optString("id");
                JSONObject audience = entry.optJSONObject("audience");
                if (audience != null) channel.homeScore = HomeDiscovery.weight(audience.optLong("active_viewers"), audience.optLong("recent_plays"));
                channel.state = availability;
                channel.fireTvUrl = studioMediaAddress(entry.optString("firetv_url"), guideUrl);
                channel.continuousUrl = studioMediaAddress(entry.optString("continuous_url"), guideUrl);
                channel.airUntil = entry.optLong("air_until_epoch_ms", 0);
                channel.number = entry.optString("number");
                channel.automaticNumber = catalog.optBoolean("automatic_channel_numbers");
                int rank = entry.optInt("channel_rating_rank", 0);
                channel.ratingRank = rank >= 1 && rank <= 9 ? rank : 10;
                if (channel.ratingRank < 10) channel.rating = entry.optString("channel_rating");
                channel.logo = entry.optString("logo_url");
                channel.programs = entry.optJSONArray("programs");
                channel.guideUrl = guideUrl;
                result.add(channel);
            }
        }
        return result;
    }

    private List<VaultItem> parseVault(JSONObject value) throws JSONException {
        return parseVault(value, false);
    }

    private List<VaultItem> parseVault(JSONObject value, boolean kidsOnly) throws JSONException {
        List<VaultItem> result = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        JSONArray items = value.getJSONArray("items");
        for (int i = 0; i < items.length(); i++) {
            JSONObject item = items.getJSONObject(i);
            if (!"movie".equals(item.optString("type")) || prohibitedAdultMedia(item)) continue;
            if (kidsOnly && !MovieRatings.kidsOnly(item.optString("content_rating"))) continue;
            String cover = item.optString("poster_url");
            String thumbnail = item.optString("thumbnail_url");
            VaultItem movie = new VaultItem(item.optString("title", "Untitled"), item.optString("year"),
                    item.optString("summary"), thumbnail.isEmpty() ? cover : thumbnail, cover, item.getString("stream_url"));
            movie.id = item.optString("id");
            movie.backdrop = item.optString("backdrop_url");
            movie.addedAt = item.optLong("added_at");
            JSONObject audience = item.optJSONObject("audience");
            if (audience != null) movie.homeScore = HomeDiscovery.weight(0, audience.optLong("recent_plays"));
            if (seen.add(movie.releaseKey())) result.add(movie);
        }
        return result;
    }

    private static final java.util.regex.Pattern M3U_ID = java.util.regex.Pattern.compile("tvg-id=\"public-channelforge\\.([^\"]+)\"");
    private static final java.util.regex.Pattern M3U_NUMBER = java.util.regex.Pattern.compile("tvg-chno=\"([^\"]+)\"");
    private static final java.util.regex.Pattern M3U_CHANNEL_RATING = java.util.regex.Pattern.compile("tvg-rating=\"([A-Z0-9-]+)\"");
    private static final java.util.regex.Pattern M3U_CHANNEL_RANK = java.util.regex.Pattern.compile("tvg-rating-rank=\"([1-9])\"");
    private static final java.util.regex.Pattern STUDIO_SLOT_PATH = java.util.regex.Pattern.compile("^/studio/[a-f0-9]{16}(?=/)");
    private static final java.util.regex.Pattern MOVIE_ACTIVITY_PATH = java.util.regex.Pattern.compile("^(/studio/[a-f0-9]{16})?/vault/([a-f0-9]{24})\\.m3u8$");
    private static final java.util.regex.Pattern LIVE_DEPARTURE_PATH = java.util.regex.Pattern.compile(
            "^(/studio/[a-f0-9]{16})?/(?:live/([a-zA-Z0-9_-]+)\\.m3u8|broadcast/([a-zA-Z0-9_-]+)/(?:master|firetv)\\.m3u8)$");
    private static final java.util.regex.Pattern CHANNEL_PLAYLIST_PATH = java.util.regex.Pattern.compile("/(?:broadcast|live)/[a-zA-Z0-9_-]+(?:/[^/]+)?\\.m3u8");

    private String studioMediaAddress(String raw, String guideAddress) {
        if (raw.isEmpty()) return "";
        try {
            URL guide = new URL(guideAddress);
            URL resolved = new URL(guide, raw);
            if (!"https".equals(resolved.getProtocol())) return "";
            // Studio stream paths are relative to its registered origin. A disk
            // snapshot may still include the tunnel hostname from a prior launch.
            String path = STUDIO_SLOT_PATH.matcher(resolved.getPath()).replaceFirst("");
            if (CHANNEL_PLAYLIST_PATH.matcher(path).matches()) {
                java.util.regex.Matcher slot = STUDIO_SLOT_PATH.matcher(guide.getPath());
                String prefix = slot.find() ? slot.group() : "";
                return new URL(guide, prefix + path + (resolved.getQuery() == null ? "" : "?" + resolved.getQuery())).toString();
            }
            return resolved.toString();
        } catch (IOException invalid) { return ""; }
    }

    private List<Channel> parseM3u(String m3u, String guideAddress) {
        List<Channel> result = new ArrayList<>();
        String info = "";
        for (String raw : m3u.split("\\r?\\n")) {
            String line = raw.trim();
            if (line.startsWith("#EXTINF:")) {
                info = line;
            } else if (!line.isEmpty() && !line.startsWith("#") && !info.isEmpty()) {
                int comma = info.indexOf(',');
                String address = studioMediaAddress(line, guideAddress);
                if (address.isEmpty()) { info = ""; continue; }
                Channel channel = new Channel(comma >= 0 ? info.substring(comma + 1).trim() : "Channel", address);
                java.util.regex.Matcher id = M3U_ID.matcher(info), number = M3U_NUMBER.matcher(info);
                if (id.find()) channel.id = id.group(1);
                if (number.find()) channel.number = number.group(1);
                java.util.regex.Matcher rating = M3U_CHANNEL_RATING.matcher(info);
                java.util.regex.Matcher rank = M3U_CHANNEL_RANK.matcher(info);
                if (rating.find()) {
                    channel.rating = rating.group(1);
                    if (java.util.Arrays.asList("X", "XX", "XXX", "X-RATED", "XXX-RATED", "R18", "18XXX", "PORN", "PORNOGRAPHIC").contains(channel.rating)) { info = ""; continue; }
                    if (rank.find()) channel.ratingRank = Integer.parseInt(rank.group(1));
                }
                result.add(channel);
                info = "";
            }
        }
        return result;
    }

    private static final long HALF_HOUR = 30 * 60 * 1000L;
    private static final int GUIDE_HOURS_AHEAD = 12;

    private void renderChannels(String creator) {
        if (activePage != Page.LIVE) {
            updateStudioStatus(creator);
            return;
        }
        View focused = getCurrentFocus();
        FocusBookmark bookmark = new FocusBookmark(liveRail);
        Object previousFocus = focused == null ? null : focused.getTag();
        liveRail.removeAllViews();
        updateStudioStatus(creator);
        renderProgramPreview();

        if (phonePortrait) {
            renderPhoneGuideControls();
            renderPhoneChannels();
            return;
        }
        LinearLayout tools = new LinearLayout(this);
        tools.setGravity(Gravity.CENTER_VERTICAL);
        guideControl(tools, phoneLayout ? "↻ SCAN CHANNELS" : "↻ SCAN FOR CHANNELS", "scan", () -> loadDirectory(), previousFocus);
        if (!tvTheme) tools.addView(text(channels.size() + " channels", 11, true));
        guideControl(tools, "‹ EARLIER", "earlier", () -> moveGuide(-1), previousFocus);
        guideControl(tools, "NOW", "now", () -> { guideOffset = 0; showLoadedChannels(); }, previousFocus);
        guideControl(tools, "LATER ›", "later", () -> moveGuide(1), previousFocus);
        guideControl(tools, guideSearch.isEmpty() ? "SEARCH GUIDE" : "SEARCH: " + guideSearch,
                "search", () -> searchGuide(), previousFocus);
        guideControl(tools, guideSortByRating ? "SORT: RATING" : "SORT: CHANNEL", "guide-sort",
                this::chooseGuideSort, previousFocus);
        addGuideStrip(tools);
        addGap(liveRail, tvTheme ? 4 : 6);
        LinearLayout filters = new LinearLayout(this);
        guideControl(filters, "ALL STUDIOS", "studio:", () -> filterGuide(""), previousFocus);
        for (Creator studio : reachableCreators()) {
            guideControl(filters, studio.name, "studio:" + studio.playlist,
                    () -> filterGuide(studio.playlist), previousFocus);
        }
        addGuideStrip(filters);
        addGap(liveRail, tvTheme ? 5 : 8);

        if (channels.isEmpty()) {
            liveRail.addView(text(loadingGuides.isEmpty() ? "No live channels are reachable. Select Scan to check again."
                    : "Finding live channels…", 14, false));
            return;
        }
        renderCompactChannels(previousFocus);
        bookmark.restore();
    }

    private void renderPhoneGuideControls() {
        LinearLayout actions = new LinearLayout(this);
        addPhoneAction(actions, guideSearch.isEmpty() ? "Search guide" : "Search: " + guideSearch,
                this::searchGuide);
        addPhoneAction(actions, "↻  Scan channels", this::loadDirectory);
        liveRail.addView(actions);
        addGap(liveRail, 5);

        LinearLayout filters = new LinearLayout(this);
        String studioName = "All studios";
        for (Creator studio : reachableCreators()) {
            if (studio.playlist.equals(guideStudio)) studioName = studio.name;
        }
        addPhoneAction(filters, studioName + " ▾", this::choosePhoneGuideStudio);
        addPhoneAction(filters, (guideOffset == 0 ? "Now" : guideTime(phoneGuideTime())) + " ▾",
                this::choosePhoneGuideTime);
        addPhoneAction(filters, guideSortByRating ? "Rating ▾" : "Sort ▾", this::chooseGuideSort);
        liveRail.addView(filters);
        addGap(liveRail, 5);
    }

    private List<JSONObject> upcomingPrograms(Channel channel, long now) {
        List<JSONObject> next = new ArrayList<>();
        if (channel.programs == null) return next;
        for (int i = 0; i < channel.programs.length() && next.size() < 7; i++) {
            JSONObject entry = channel.programs.optJSONObject(i);
            if (isGuideProgram(entry) && guideTimeMillis(entry, "start") > now) next.add(entry);
        }
        return next;
    }

    private void renderCompactChannels(Object previousFocus) {
        long moment = phoneGuideTime();
        List<Integer> displayed = displayedGuideIndices();
        if (displayed.isEmpty()) {
            liveRail.addView(text("No channels match this search.", 13, false));
            return;
        }
        final int upcomingSlots = 7;
        LinearLayout schedule = new LinearLayout(this);
        schedule.setOrientation(LinearLayout.VERTICAL);
        schedule.setMinimumWidth(dp(1120));
        HorizontalScrollView viewport = new HorizontalScrollView(this);
        viewport.setFillViewport(true);
        viewport.addView(schedule, new FrameLayout.LayoutParams(-2, -2));
        liveRail.addView(viewport);
        if (tvTheme) addTvGuideHeadings(schedule);
        showProgram(channels.get(displayed.get(0)));
        for (int index : displayed) {
            Channel channel = channels.get(index);
            JSONObject current = guideProgramAt(channel, moment);
            List<JSONObject> next = upcomingPrograms(channel, moment);
            LinearLayout row = new LinearLayout(this);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(dp(5), dp(tvTheme ? 2 : 4), dp(5), dp(tvTheme ? 2 : 4));
            row.setBackground(tvTheme ? tvSurface(false) : phonePanel(false, 8));
            String art = channelArtwork(channel, current);
            if (!art.isEmpty() || tvTheme) {
                ImageView artwork = visibleArtwork(art);
                artwork.setScaleType(ImageView.ScaleType.CENTER_CROP);
                artwork.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
                artwork.setBackground(tvTheme ? tvSurface(false) : phonePanel(false, 7));
                artwork.setClipToOutline(true);
                row.addView(artwork, new LinearLayout.LayoutParams(dp(phoneLayout ? 64 : 76), dp(phoneLayout || tvTheme ? 34 : 38)));

            }
            addCompactCell(row, "CH " + displayNumber(channel, index) + guideRatingLabel(channel), channel.name, 1.2f);
            boolean saved = isFavorite(channel);
            TextView star = navigationButton(saved ? "★" : "☆");
            star.setTag("compact-favorite:" + channel.url);
            star.setContentDescription("Favorite " + channel.name);
            star.setOnClickListener(view -> toggleFavorite(channel, star));
            if (tvTheme) {
                star.setPadding(0, 0, 0, 0);
                star.setGravity(Gravity.CENTER);
                row.addView(star, new LinearLayout.LayoutParams(dp(29), -2));
            } else row.addView(star);
            String tag = "compact-watch:" + channel.url;
            guideControl(row, tvTheme ? "▶ Watch Live" : phoneLayout ? "▶ WATCH" : "▶ WATCH LIVE", tag, () -> play(channel), previousFocus);
            View watch = row.findViewWithTag(tag);
            watch.setContentDescription("Watch live: " + channel.name);
            if (tvTheme) watch.getLayoutParams().width = dp(91);
            watch.setOnFocusChangeListener((view, focused) -> {
                if (tvTheme) {
                    row.setBackground(tvSurface(focused));
                    view.setBackground(tvSurface(focused));
                }
                if (focused) { playMenuSound(); showProgram(channel); }
            });
            addGuideProgram(row, channel, current, guideOffset == 0, moment, 0);
            for (int slot = 0; slot < upcomingSlots; slot++) {
                addGuideProgram(row, channel, slot < next.size() ? next.get(slot) : null, false, moment, slot + 1);
            }
            schedule.addView(row);
            addGap(schedule, tvTheme ? 2 : 3);
        }
        if (tvTheme) linkGuideRows(schedule);
    }

    private void linkGuideRows(LinearLayout schedule) {
        List<List<View>> rows = new ArrayList<>();
        for (int index = 0; index < schedule.getChildCount(); index++) {
            View row = schedule.getChildAt(index);
            ArrayList<View> buttons = row.getFocusables(View.FOCUS_FORWARD);
            if (buttons.isEmpty()) continue;
            for (View button : buttons) if (button.getId() == View.NO_ID) button.setId(View.generateViewId());
            rows.add(buttons);
        }
        for (int index = 0; index < rows.size(); index++) {
            List<View> row = rows.get(index);
            for (int column = 0; column < row.size(); column++) {
                View button = row.get(column);
                button.setNextFocusLeftId(column == 0 ? navButtons.get(Page.LIVE).getId() : row.get(column-1).getId());
                button.setNextFocusRightId(row.get(Math.min(column+1,row.size()-1)).getId());
                if (index > 0) button.setNextFocusUpId(rows.get(index-1).get(Math.min(column,rows.get(index-1).size()-1)).getId());
                if (index+1 < rows.size()) button.setNextFocusDownId(rows.get(index+1).get(Math.min(column,rows.get(index+1).size()-1)).getId());
                else button.setNextFocusDownId(button.getId());
            }
        }
    }

    private void addTvGuideHeadings(LinearLayout schedule) {
        LinearLayout labels = new LinearLayout(this);
        labels.setGravity(Gravity.CENTER_VERTICAL);
        labels.setPadding(dp(5), 0, dp(5), 0);
        labels.setBackground(surface(new int[]{color("#1B3046"), color("#132439")}, 0, 0, 6));
        String[] titles = {"Channel", "On Now", "Up Next", "Later", "Later 2", "Later 3", "Later 4", "Later 5", "Later 6"};
        labels.addView(new Space(this), new LinearLayout.LayoutParams(dp(76), 1));
        for (int i = 0; i < titles.length; i++) {
            TextView title = text(i == 1 && guideOffset != 0 ? guideTime(phoneGuideTime()) : titles[i], 13, true);
            title.setTextColor(color("#C3DBF1"));
            title.setPadding(dp(5), 0, 0, 0);
            title.setSingleLine(true);
            labels.addView(title, new LinearLayout.LayoutParams(0, -2, i == 0 ? 1.2f : 1f));
            if (i == 0) labels.addView(new Space(this), new LinearLayout.LayoutParams(dp(125), 1));
        }
        schedule.addView(labels, new LinearLayout.LayoutParams(-1, dp(25)));
        addGap(schedule, 4);
    }

    private void addCompactCell(LinearLayout row, String label, String value, float weight) {
        LinearLayout cell = new LinearLayout(this);
        cell.setOrientation(LinearLayout.VERTICAL);
        cell.setPadding(dp(5), 0, dp(5), 0);
        TextView heading = text(label, 10, true);
        heading.setTextColor(color("#6BEAFF"));
        heading.setSingleLine(true);
        heading.setPadding(0, 0, 0, 0);
        TextView title = text(value, 13, true);
        title.setPadding(0, 0, 0, 0);
        title.setSingleLine(true);
        title.setEllipsize(TextUtils.TruncateAt.END);
        cell.addView(heading);
        cell.addView(title);
        row.addView(cell, new LinearLayout.LayoutParams(0, -2, weight));
    }

    private void addGuideProgram(LinearLayout row, Channel channel, JSONObject program, boolean airing, long moment, int column) {
        LinearLayout cell = new LinearLayout(this);
        cell.setOrientation(LinearLayout.VERTICAL);
        cell.setPadding(dp(5), dp(2), dp(4), dp(2));
        cell.setGravity(Gravity.CENTER_VERTICAL);
        String title = program == null ? "Schedule unavailable" : program.optString("title");
        String displayTitle = shortProgramTitle(title);
        TextView label = text(displayTitle, 13, true);
        label.setPadding(0, 0, 0, 0);
        label.setSingleLine(true);
        label.setEllipsize(TextUtils.TruncateAt.END);
        cell.addView(label);
        if (program != null) {
            long start = guideTimeMillis(program, "start");
            String time = start > 0 ? guideTime(start) : "";
            String detail = airing ? "" : title.substring(displayTitle.length()).replaceFirst("^ · ", "");
            LinearLayout timing = new LinearLayout(this);
            timing.setGravity(Gravity.CENTER_VERTICAL);
            TextView info = text(time.isEmpty() ? detail : detail.isEmpty() ? time : time + " · " + detail, 11, false);
            info.setTextColor(color("#B3C9DE"));
            info.setPadding(0, 0, 0, 0);
            info.setSingleLine(true);
            info.setEllipsize(TextUtils.TruncateAt.END);
            timing.addView(info, new LinearLayout.LayoutParams(airing ? -2 : 0, -2, airing ? 0 : 1));
            if (airing) {
                LinearLayout meter = new LinearLayout(this);
                meter.setOrientation(LinearLayout.VERTICAL);
                addHomeProgress(meter, program, moment);
                timing.addView(meter, new LinearLayout.LayoutParams(0, -2, 1));
            }
            cell.addView(timing);
            cell.setFocusable(true);
            cell.setTag("compact-program:" + channel.url + ":" + column);
            cell.setContentDescription(time.isEmpty() ? title : time + " · " + title);
            cell.setOnFocusChangeListener((view, focused) -> {
                cell.setBackground(focused ? tvTheme ? tvSurface(true) : phonePanel(false, 5) : null);
                if (focused) showProgram(channel);
            });
            cell.setOnClickListener(view -> new AlertDialog.Builder(this).setTitle(title)
                    .setMessage(guideTime(guideTimeMillis(program, "start")) + " – " + guideTime(guideTimeMillis(program, "stop")))
                    .setPositiveButton("Watch live", (dialog, which) -> play(channel))
                    .setNegativeButton("Close", null).show());
        }
        row.addView(cell, new LinearLayout.LayoutParams(0, -2, 1));
    }

    private String shortProgramTitle(String title) {
        return title.split(" · S\\d+E\\d+", 2)[0];
    }

    private void addPhoneAction(LinearLayout row, String label, Runnable action) {
        TextView button = navigationButton(label);
        button.setTextSize(12);
        button.setBackground(phonePanel(false, 7));
        button.setOnClickListener(v -> action.run());
        addPhoneAction(row, button);
    }

    private void addPhoneAction(LinearLayout row, TextView button) {
        button.setGravity(Gravity.CENTER);
        button.setSingleLine(false);
        button.setMaxLines(2);
        button.setEllipsize(android.text.TextUtils.TruncateAt.END);
        button.setMinHeight(dp(44));
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(0, -1, 1);
        if (row.getChildCount() > 0) layout.setMarginStart(dp(8));
        row.addView(button, layout);
    }

    private void choosePhoneGuideStudio() {
        List<Creator> options = reachableCreators();
        String[] names = new String[options.size() + 1];
        names[0] = "All studios";
        int selected = 0;
        for (int i = 0; i < options.size(); i++) {
            Creator studio = options.get(i);
            names[i + 1] = studio.name;
            if (studio.playlist.equals(guideStudio)) selected = i + 1;
        }
        new AlertDialog.Builder(this).setTitle("Filter by studio").setSingleChoiceItems(names, selected, (dialog, which) -> {
            dialog.dismiss();
            filterGuide(which == 0 ? "" : options.get(which - 1).playlist);
        }).setNegativeButton("Cancel", null).show();
    }

    private long phoneGuideTime() {
        return System.currentTimeMillis() + 2L * guideOffset * HALF_HOUR;
    }

    private void choosePhoneGuideTime() {
        long now = System.currentTimeMillis();
        String[] times = new String[GUIDE_HOURS_AHEAD + 2];
        for (int i = 0; i < times.length; i++) {
            times[i] = i == 1 ? "Now" : guideTime(now + 2L * (i - 1) * HALF_HOUR);
        }
        new AlertDialog.Builder(this).setTitle("Guide time").setSingleChoiceItems(times, guideOffset + 1, (dialog, which) -> {
            dialog.dismiss();
            guideOffset = which - 1;
            showLoadedChannels();
        }).setNegativeButton("Cancel", null).show();
    }

    private void renderPhoneChannels() {
        if (channels.isEmpty()) {
            liveRail.addView(text(loadingGuides.isEmpty() ? "No live channels are reachable. Select Scan to check again."
                    : "Finding live channels…", 14, false));
            return;
        }
        long guideTime = phoneGuideTime();
        List<Integer> displayed = displayedGuideIndices();
        liveRail.addView(sectionTitle("CHANNELS (" + displayed.size() + ")", "#ECF7FF"));
        Channel first = null;
        for (int i : displayed) {
            Channel channel = channels.get(i);
            if (first == null) first = channel;
            LinearLayout card = new LinearLayout(this);
            card.setGravity(Gravity.CENTER_VERTICAL);
            card.setBackground(phonePanel((i & 1) == 1, 9));
            card.setPadding(dp(5), dp(4), dp(5), dp(4));
            FrameLayout mark = new FrameLayout(this);
            mark.setBackground(phonePanel((i & 1) == 1, 7));
            mark.setClipToOutline(true);
            TextView markLabel = text("CH " + displayNumber(channel, i), 13, true);
            markLabel.setGravity(Gravity.CENTER);
            markLabel.setTextColor(color("#52F0FB"));
            mark.addView(markLabel, new FrameLayout.LayoutParams(-1, -1));
            JSONObject scheduled = guideProgramAt(channel, guideTime);
            String art = channelArtwork(channel, scheduled);
            if (!art.isEmpty()) {
                ImageView logo = visibleArtwork(art);
                logo.setScaleType(ImageView.ScaleType.CENTER_CROP);
                logo.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
                mark.addView(logo, new FrameLayout.LayoutParams(-1, -1));

            }
            card.addView(mark, new LinearLayout.LayoutParams(dp(60), dp(46)));
            LinearLayout identity = new LinearLayout(this);
            identity.setOrientation(LinearLayout.VERTICAL);
            identity.setPadding(dp(8), 0, 0, 0);
            TextView station = text("CH " + displayNumber(channel, i) + guideRatingLabel(channel) + "  •  " + channel.studio, 11, false);
            station.setTextColor(color("#8DBAD5"));
            station.setPadding(0, 0, 0, 0);
            station.setMaxLines(1);
            station.setEllipsize(TextUtils.TruncateAt.END);
            identity.addView(station);
            TextView name = text(channel.name, 14, true);
            name.setPadding(0, dp(2), 0, 0);
            name.setSingleLine(true);
            name.setEllipsize(TextUtils.TruncateAt.END);
            identity.addView(name);
            String program = scheduled == null ? "No program listed" : scheduled.optString("title", "No program listed");
            long start = scheduled == null ? 0 : guideTimeMillis(scheduled, "start");
            TextView summary = text(start > 0 ? guideTime(start) + " · " + shortProgramTitle(program) : shortProgramTitle(program), 12, false);
            summary.setTextColor(color("#BED3E8"));
            summary.setPadding(0, dp(2), 0, dp(2));
            summary.setMaxLines(1);
            summary.setEllipsize(TextUtils.TruncateAt.END);
            identity.addView(summary);
            List<JSONObject> upcoming = upcomingPrograms(channel, guideTime);
            if (!upcoming.isEmpty()) {
                LinearLayout upcomingRow = new LinearLayout(this);
                for (JSONObject entry : upcoming) {
                    TextView next = text(guideTime(guideTimeMillis(entry, "start")) + " · "
                            + shortProgramTitle(entry.optString("title")), 11, false);
                    next.setSingleLine(true);
                    next.setPadding(0, dp(2), dp(14), 0);
                    upcomingRow.addView(next);
                }
                addHorizontalStrip(identity, upcomingRow);
            }
            if (guideOffset == 0 && scheduled != null) {
                long scheduledStart = guideTimeMillis(scheduled, "start");
                long duration = guideTimeMillis(scheduled, "stop") - scheduledStart;
                if (duration > 0) {
                    ProgressBar progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
                    progress.setMax(1000);
                    progress.setProgress((int) Math.min(1000, Math.max(0, 1000 * (guideTime - scheduledStart) / duration)));
                    progress.setProgressTintList(android.content.res.ColorStateList.valueOf(color("#1FE3F9")));
                    identity.addView(progress, new LinearLayout.LayoutParams(-1, dp(5)));
                }
            }
            card.addView(identity, new LinearLayout.LayoutParams(0, -2, 1));
            LinearLayout controls = new LinearLayout(this);
            controls.setPadding(dp(5), 0, 0, 0);
            controls.setGravity(Gravity.CENTER_VERTICAL);
            boolean saved = isFavorite(channel);
            TextView favorite = navigationButton(saved ? "★" : "☆");
            favorite.setContentDescription((saved ? "Remove from favorites: " : "Add to favorites: ") + channel.name);
            favorite.setGravity(Gravity.CENTER);
            favorite.setPadding(0, 0, 0, 0);
            favorite.setTextSize(19);
            favorite.setMinHeight(dp(44));
            favorite.setBackgroundColor(Color.TRANSPARENT);
            favorite.setOnClickListener(v -> toggleFavorite(channel, favorite));
            controls.addView(favorite, new LinearLayout.LayoutParams(dp(44), -2));
            TextView watch = navigationButton("▶");
            watch.setContentDescription("Watch live: " + channel.name);
            watch.setGravity(Gravity.CENTER);
            watch.setPadding(0, 0, 0, 0);
            watch.setTextSize(17);
            watch.setMinHeight(dp(44));
            watch.setBackground(phonePanel(false, 7));
            watch.setOnClickListener(v -> play(channel));
            controls.addView(watch, new LinearLayout.LayoutParams(dp(44), -2));
            card.addView(controls);
            liveRail.addView(card);
            addGap(liveRail, 5);
        }
        if (first == null) liveRail.addView(text("No channels match this search.", 13, false));
        else showProgram(first);
        addPhoneBackdrop(liveRail, 90);
    }

    private void addGuideStrip(LinearLayout contents) {
        addHorizontalStrip(liveRail, contents);
    }

    private void addHorizontalStrip(LinearLayout parent, LinearLayout contents) {
        if (tvTheme) {
            ArrayList<View> buttons = contents.getFocusables(View.FOCUS_FORWARD);
            for (View button : buttons) if (button.getId() == View.NO_ID) button.setId(View.generateViewId());
            for (int index = 0; index < buttons.size(); index++) {
                View button = buttons.get(index);
                button.setNextFocusLeftId(index > 0 ? buttons.get(index-1).getId() : navButtons.get(activePage).getId());
                button.setNextFocusRightId(buttons.get(Math.min(index+1,buttons.size()-1)).getId());
            }
        }
        HorizontalScrollView viewport = new HorizontalScrollView(this);
        viewport.setHorizontalScrollBarEnabled(false);
        viewport.setFillViewport(true);
        viewport.addView(contents);
        parent.addView(viewport);
    }


    private void guideControl(LinearLayout row, String label, String id, Runnable action, Object previous) {
        TextView button = navigationButton(label);
        button.setTag(id);
        button.setOnClickListener(view -> action.run());
        if (id.equals("studio:" + guideStudio) || (guideOffset == 0 && "now".equals(id))) {
            button.setTextColor(color("#FFF088"));
        }
        if (tvTheme && activePage == Page.LIVE) {
            button.setMinHeight(dp(26));
            button.setTextSize(12);
        }
        if (tvTheme && id.equals("home-watch")) {
            button.setTextColor(color("#031823"));
            button.setBackground(surface(new int[]{color("#1BF1FC"), color("#03CBE8")}, 0, 0, 8));
            button.setOnFocusChangeListener((view, focused) -> view.setBackground(surface(
                    new int[]{color(focused ? "#7AFAFF" : "#1BF1FC"), color("#03CBE8")},
                    color("#FFFFFF"), focused ? 2 : 0, 8)));
        }
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-2, -2);
        layout.setMargins(0, 0, dp(5), 0);
        row.addView(button, layout);
        if (id.equals(previous)) button.requestFocus();
    }

    private void moveGuide(int direction) {
        guideOffset = Math.max(-1, Math.min(GUIDE_HOURS_AHEAD, guideOffset + direction));
        showLoadedChannels();
    }

    private void filterGuide(String playlist) {
        guideStudio = playlist;
        showLoadedChannels();
    }

    private void chooseGuideSort() {
        new AlertDialog.Builder(this).setTitle("Sort live channels")
                .setSingleChoiceItems(new String[]{"Channel order", "Rating, lowest first"}, guideSortByRating ? 1 : 0,
                        (dialog, which) -> {
                            guideSortByRating = which == 1;
                            dialog.dismiss();
                            showLoadedChannels();
                        })
                .setNegativeButton("Cancel", null).show();
    }

    private List<Integer> displayedGuideIndices() {
        List<Integer> indices = new ArrayList<>();
        for (int i = 0; i < channels.size(); i++) {
            if (matchesGuide(channels.get(i))) indices.add(i);
        }
        if (guideSortByRating) Collections.sort(indices, (left, right) ->
                Integer.compare(channels.get(left).ratingRank, channels.get(right).ratingRank));
        return indices;
    }

    private String guideRatingLabel(Channel channel) {
        if (!channel.rating.isEmpty()) return "  •  " + channel.rating;
        return guideSortByRating ? "  •  Unrated" : "";
    }

    private void searchGuide() {
        EditText query = new EditText(this);
        query.setSingleLine(true);
        query.setHint("Channel, studio, or program");
        query.setText(guideSearch);
        new AlertDialog.Builder(this).setTitle("Search the guide").setView(query)
                .setNegativeButton("Cancel", null).setPositiveButton("Search", (dialog, which) -> {
                    guideSearch = query.getText().toString().trim();
                    showLoadedChannels();
                }).show();
    }

    private boolean matchesGuide(Channel channel) {
        String query = guideSearch.toLowerCase(Locale.ROOT);
        if (query.isEmpty() || (channel.name + " " + channel.studio).toLowerCase(Locale.ROOT).contains(query)) return true;
        if (channel.programs == null) return false;
        for (int i = 0; i < channel.programs.length(); i++) {
            JSONObject program = channel.programs.optJSONObject(i);
            if (isGuideProgram(program) && program.optString("title").toLowerCase(Locale.ROOT).contains(query)) return true;
        }
        return false;
    }

    private void renderProgramPreview() {
        LinearLayout preview = new LinearLayout(this);
        preview.setBaselineAligned(false);
        TextView screen = text("SELECT A CHANNEL FROM THE GUIDE", 9, true);
        screen.setGravity(Gravity.CENTER);
        screen.setLetterSpacing(.13f);
        screen.setTextColor(color("#A1D5E8"));
        screen.setBackground(surface(new int[]{color("#1C1944"), color("#160E26"), color("#080818")},
                color("#26D6F2"), 1, 8));
        LinearLayout.LayoutParams screenLayout = new LinearLayout.LayoutParams(0, -1, .62f);
        screenLayout.setMargins(0, 0, dp(8), 0);
        landscapeProgramArtwork = null;
        if (phoneLayout && !phonePortrait) {
            FrameLayout cover = new FrameLayout(this);
            cover.setBackground(phonePanel(true, 9));
            cover.setClipToOutline(true);
            landscapeProgramArtwork = new ImageView(this);
            landscapeProgramArtwork.setScaleType(ImageView.ScaleType.CENTER_CROP);
            landscapeProgramArtwork.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            cover.addView(landscapeProgramArtwork, new FrameLayout.LayoutParams(-1, -1));
            TextView nowLabel = sectionTitle("▶  NOW PLAYING", "#B3F6FF");
            nowLabel.setBackground(phonePanel(true, 5));
            nowLabel.setPadding(dp(7), dp(3), dp(7), dp(3));
            FrameLayout.LayoutParams tag = new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.START);
            tag.setMargins(dp(8), dp(7), dp(8), 0);
            cover.addView(nowLabel, tag);
            preview.addView(cover, screenLayout);
        } else if (!phonePortrait) preview.addView(screen, screenLayout);
        FrameLayout card = new FrameLayout(this);
        card.setBackground(surface(new int[]{color("#10162C"), color("#2C1350")}, color("#26D6F2"), 1, 8));
        if (tvTheme) card.setBackground(tvSurface(false));
        else if (phoneLayout) card.setBackground(phonePanel(phonePortrait, 11));
        if (programArtwork != null) programArtwork.removeCallbacks(previewClock);
        previewChannel = null;
        programArtwork = new ImageView(this);
        programArtwork.setScaleType(ImageView.ScaleType.CENTER_CROP);
        programArtwork.setAlpha(.86f);
        ImageView previewArtwork = programArtwork;
        FrameLayout.LayoutParams artworkLayout = new FrameLayout.LayoutParams(-1, -1, Gravity.RIGHT);
        card.addView(programArtwork, artworkLayout);
        card.addOnLayoutChangeListener((view, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom) -> {
            int width = Math.round((right - left) * .68f);
            if (width > 0 && artworkLayout.width != width) {
                artworkLayout.width = width;
                previewArtwork.setLayoutParams(artworkLayout);
            }
        });
        View artworkShade = new View(this);
        artworkShade.setBackground(new GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT,
                new int[]{color("#FF0A1328"), color("#F80A1328"), color("#800A1328"), color("#220A1328")}));
        card.addView(artworkShade, new FrameLayout.LayoutParams(-1, -1));
        card.setClipToOutline(true);
        LinearLayout detail = new LinearLayout(this);
        detail.setOrientation(LinearLayout.VERTICAL);
        detail.setPadding(dp(8), dp(phonePortrait ? 6 : 4), dp(8), dp(phonePortrait ? 5 : 2));
        TextView now = sectionTitle("▶  NOW PLAYING", "#5EF4FF");
        now.setPadding(dp(6), dp(1), dp(6), dp(1));
        if (phonePortrait) now.setBackground(phonePanel(true, 5));
        if (phonePortrait || !phoneLayout) detail.addView(now, new LinearLayout.LayoutParams(-2, -2));
        programTitle = text("Select a channel from the guide", tvTheme ? 20 : 17, true);
        programTitle.setTextColor(color(phoneLayout ? "#F3F8FF" : "#FFF16B"));
        if (neonTheme()) programTitle.setTypeface(Typeface.create("sans-serif-condensed", Typeface.BOLD_ITALIC));
        if (phonePortrait) programTitle.setMaxLines(2);
        else programTitle.setSingleLine(true);
        programTitle.setPadding(dp(6), dp(1), dp(6), dp(2));
        programTitle.setEllipsize(android.text.TextUtils.TruncateAt.END);
        detail.addView(programTitle);
        programTime = text("", 12, true);
        programTime.setTextColor(color("#AECCE9"));
        programTime.setPadding(dp(6), 0, dp(6), dp(2));
        detail.addView(programTime);
        programProgress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        programProgress.setMax(1000);
        programProgress.setProgressTintList(android.content.res.ColorStateList.valueOf(color("#42F9DC")));
        detail.addView(programProgress, new LinearLayout.LayoutParams(-1, dp(5)));
        LinearLayout timing = new LinearLayout(this);
        programElapsed = text("", 9, true);
        programDuration = text("", 9, true);
        programElapsed.setPadding(dp(6), dp(1), dp(6), 0);
        programDuration.setPadding(dp(6), dp(1), dp(6), 0);
        timing.addView(programElapsed, new LinearLayout.LayoutParams(0, -2, 1));
        timing.addView(programDuration);
        detail.addView(timing);
        card.addView(detail, new FrameLayout.LayoutParams(-1, -2, tvTheme ? Gravity.CENTER_VERTICAL : Gravity.TOP));
        if (phonePortrait) {
            card.setMinimumHeight(dp(92));
            preview.addView(card, new LinearLayout.LayoutParams(-1, -2));
            liveRail.addView(preview, new LinearLayout.LayoutParams(-1, -2));
        } else {
            preview.addView(card, new LinearLayout.LayoutParams(0, -1, 1));
            int previewHeight = phoneLayout ? 63 : tvTheme ? 77
                    : getResources().getConfiguration().screenHeightDp < 420 ? 82 : 98;
            liveRail.addView(preview, new LinearLayout.LayoutParams(-1, dp(previewHeight)));
        }
        addGap(liveRail, tvTheme ? 5 : phoneLayout ? 6 : 8);
    }

    private String guideTime(long milliseconds) {
        return android.text.format.DateFormat.getTimeFormat(this).format(new Date(milliseconds));
    }

    private void showProgram(Channel channel) {
        previewChannel = channel;
        programArtwork.removeCallbacks(previewClock);
        programArtwork.postDelayed(previewClock, 3000);
        updateProgram(channel);
    }

    private JSONObject programAt(Channel channel, long time) {
        if (channel.programs == null) return null;
        for (int i = 0; i < channel.programs.length(); i++) {
            JSONObject entry = channel.programs.optJSONObject(i);
            if (entry != null && guideTimeMillis(entry, "start") <= time && guideTimeMillis(entry, "stop") > time)
                return entry;
        }
        return null;
    }

    private static boolean isGuideProgram(JSONObject item) {
        return item != null && !"interstitial".equals(item.optString("type"));
    }

    private JSONObject guideProgramAt(Channel channel, long time) {
        JSONObject item = programAt(channel, time);
        return isGuideProgram(item) ? item : null;
    }

    private void updateProgram(Channel channel) {
        long now = System.currentTimeMillis();
        JSONObject item = guideProgramAt(channel, now);
        programTitle.setText(item == null ? channel.name : item.optString("title", channel.name));
        programTime.setText(channel.studio + (channel.number.isEmpty() ? "" : "  •  CH " + channel.number)
                + (item == null || item.optString("content_rating").isEmpty() ? "" : "  •  " + item.optString("content_rating")));
        long duration = item == null ? 0 : guideTimeMillis(item, "stop") - guideTimeMillis(item, "start");
        long elapsed = item == null ? 0 : now - guideTimeMillis(item, "start");
        programProgress.setProgress(duration <= 0 ? 0 : (int) Math.min(1000, 1000 * elapsed / duration));
        programElapsed.setText(duration <= 0 ? "" : elapsedTime(elapsed));
        programDuration.setText(duration <= 0 ? "" : elapsedTime(duration));
        String[] artwork = item == null ? new String[0] : new String[]{
                item.optString("backdrop_url"), item.optString("series_poster_url"), item.optString("poster_url")};
        String artworkKey = android.text.TextUtils.join("\n", artwork);
        if (artworkKey.equals(programArtwork.getTag())) return;
        ImageView view = programArtwork;
        ImageView wideArtwork = landscapeProgramArtwork;
        view.setTag(artworkKey);
        view.setImageDrawable(null);
        if (wideArtwork != null) wideArtwork.setImageDrawable(null);
        if (!artworkKey.trim().isEmpty()) posterLoader.execute(() -> {
            Set<String> tried = new HashSet<>();
            for (String url : artwork) {
                if (url.isEmpty() || !tried.add(url)) continue;
                Bitmap image = posterBitmap(url, true);
                if (image == null) continue;
                runOnUiThread(() -> {
                    if (view.isAttachedToWindow() && artworkKey.equals(view.getTag())) {
                        view.setImageBitmap(image);
                        if (wideArtwork != null) wideArtwork.setImageBitmap(image);
                    }
                });
                break;
            }
        });
    }

    private String elapsedTime(long milliseconds) {
        long seconds = milliseconds / 1000;
        return String.format(Locale.US, "%d:%02d", seconds / 60, seconds % 60);
    }

    private String[] currentAndNext(Channel channel) {
        String[] titles = {"", ""};
        if (channel.programs == null) return titles;
        long now = System.currentTimeMillis();
        for (int i = 0; i < channel.programs.length(); i++) {
            JSONObject current = channel.programs.optJSONObject(i);
            if (current == null || guideTimeMillis(current, "start") > now || guideTimeMillis(current, "stop") <= now)
                continue;
            titles[0] = current.optString("title");
            JSONObject next = channel.programs.optJSONObject(i + 1);
            if (next != null) titles[1] = next.optString("title");
            break;
        }
        return titles;
    }

    private void updateStudioStatus(String creator) {
        if (tvTheme || phoneLayout && !phonePortrait) {
            status.setVisibility(directoryStale || !staleGuides.isEmpty() ? View.VISIBLE : View.GONE);
        }
        if (phonePortrait) {
            String freshness = directoryStale || !staleGuides.isEmpty() ? "  •  Last known guide" : "";
            if (!cinemaScreen) {
                int count = channels.size();
                status.setText(count + (count == 1 ? " channel" : " channels") + freshness);
            } else if (movieShelfLoaded) {
                status.setText(vaultItems.size() + (nextMovieOffset >= 0 ? "+" : "")
                        + (vaultItems.size() == 1 && nextMovieOffset < 0 ? " movie" : " movies"));
            } else {
                status.setText(moviePageLoading ? "Finding movies…" : "Rewind Cinema");
            }
            return;
        }
        status.setText("●  " + creator.toUpperCase(Locale.US) + "  •  " + channels.size()
                + " CHANNELS" + (directoryStale || !staleGuides.isEmpty() ? "  •  LAST KNOWN GUIDE" : "") + "  •  " + (movieShelfLoaded
                ? vaultItems.size() + (nextMovieOffset >= 0 ? "+" : "") + " MOVIES"
                : moviePageLoading ? "CHECKING MOVIES" : "REWIND CINEMA"));
    }

    private void reloadMovieFilters(Creator creator) {
        moviePageLoading = false;
        moreMovies = null;
        nextMovieOffset = -1;
        vaultItems.clear();
        movieShelfLoaded = false;
        status.setText("Searching " + creator.name + "…");
        loadMoviePage(creator, 0);
        renderMovies(creator);
    }

    private void addMovieFilters(Creator creator) {
        String[] decades = {"all", "60s", "70s", "80s", "90s", "2000s", "recent"};
        String[] labels = {"All decades", "60s", "70s", "80s", "90s", "2000s", "2010+"};
        LinearLayout strip = new LinearLayout(this);
        TextView kids = navigationButton(movieKidsOnly ? "✓ Kids only · 16 & under" : "Kids only · 16 & under");
        kids.setSelected(movieKidsOnly);
        kids.setContentDescription("Kids only, known ratings through age 16, " + (movieKidsOnly ? "on" : "off") + ". Unrated movies hidden when on.");
        if (movieKidsOnly) kids.setTextColor(color("#FFF088"));
        kids.setOnClickListener(v -> { movieKidsOnly = !movieKidsOnly; reloadMovieFilters(creator); });
        TextView search = navigationButton(movieSearch.isEmpty() ? "Search movies" : movieSearch);
        search.setOnClickListener(v -> searchMovies(creator));
        if (phonePortrait) {
            kids.setText(movieKidsOnly ? "✓ Kids only\n16 & under" : "Kids only\n16 & under");
            kids.setTextSize(12);
            int selected = Math.max(0, java.util.Arrays.asList(decades).indexOf(movieDecade));
            addPhoneAction(strip, search);
            addPhoneAction(strip, labels[selected] + " ▾", () -> new AlertDialog.Builder(this)
                    .setTitle("Filter by decade").setSingleChoiceItems(labels, selected, (dialog, which) -> {
                        dialog.dismiss();
                        movieDecade = decades[which];
                        reloadMovieFilters(creator);
                    }).setNegativeButton("Cancel", null).show());
            movieRail.addView(strip);
            addGap(movieRail, 8);
            LinearLayout metadata = new LinearLayout(this);
            addPhoneAction(metadata, kids);
            addMovieChoices(metadata, creator, true);
            addMovieChoices(metadata, creator, false);
            if (metadata.getChildCount() > 0) {
                movieRail.addView(metadata);
                addGap(movieRail, 8);
            }
            return;
        }
        strip.addView(kids);
        for (int i = 0; i < decades.length; i++) {
            String value = decades[i], label = i == 0 ? "ALL" : labels[i].toUpperCase(Locale.ROOT);
            TextView button = navigationButton(label);
            button.setSelected(value.equals(movieDecade));
            if (button.isSelected()) button.setTextColor(color("#FFF088"));
            button.setContentDescription(label + (button.isSelected() ? ", selected" : ""));
            button.setOnClickListener(v -> { movieDecade = value; reloadMovieFilters(creator); });
            strip.addView(button);
        }
        strip.addView(search);
        addMovieChoices(strip, creator, true);
        addMovieChoices(strip, creator, false);
        addHorizontalStrip(movieRail, strip);
    }

    private void searchMovies(Creator creator) {
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setText(movieSearch);
        new AlertDialog.Builder(this).setTitle("Search movies").setView(input)
                .setPositiveButton("Search", (d,w) -> { movieSearch = input.getText().toString().trim(); reloadMovieFilters(creator); })
                .setNeutralButton("Clear", (d,w) -> { movieSearch = ""; reloadMovieFilters(creator); })
                .setNegativeButton("Cancel", null).show();
    }

    private void addMovieChoices(LinearLayout row, Creator creator, boolean genres) {
        JSONArray options = genres ? movieGenres : movieRatings;
        if (options == null || options.length() == 0) return;
        String all = genres ? "All genres" : "All ratings";
        String selected = genres ? movieGenre : movieRating;
        TextView button = navigationButton(selected.isEmpty() ? all : selected);
        String[] names = new String[options.length() + 1];
        names[0] = all;
        for (int i = 0; i < options.length(); i++) names[i + 1] = options.optString(i);
        button.setOnClickListener(v -> new AlertDialog.Builder(this).setTitle(all)
                .setItems(names, (d,index) -> {
                    String value = index == 0 ? "" : names[index];
                    if (genres) movieGenre = value; else movieRating = value;
                    reloadMovieFilters(creator);
                }).show());
        if (phonePortrait) addPhoneAction(row, button);
        else row.addView(button);
    }

    private void renderMovies(Creator creator) {
        movieRail.removeAllViews();
        updateStudioStatus(creator.name);
        FrameLayout hero = new FrameLayout(this);
        hero.setBackground(surface(new int[]{color("#10172D"), color("#2A153C")}, color("#38DDF5"), 1, 11));
        hero.setClipToOutline(true);
        ImageView artwork = new ImageView(this);
        artwork.setImageResource(R.drawable.cinema_hero);
        artwork.setScaleType(ImageView.ScaleType.CENTER_CROP);
        hero.addView(artwork, new FrameLayout.LayoutParams(-1, -1));
        TextView title = sectionTitle("REWIND CINEMA", "#F5F7FF");
        android.text.SpannableString heading = new android.text.SpannableString("REWIND CINEMA");
        heading.setSpan(new android.text.style.ForegroundColorSpan(color("#FF48C8")), 7, heading.length(), 0);
        title.setText(heading);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD_ITALIC);
        title.setTextSize(compactTouchLayout ? 25 : 32);
        title.setGravity(Gravity.CENTER);
        hero.addView(title, new FrameLayout.LayoutParams(-1, -1));
        movieRail.addView(hero, new LinearLayout.LayoutParams(-1, dp(compactTouchLayout ? 62 : 84)));
        addGap(movieRail, 6);
        LinearLayout studios = new LinearLayout(this);
        for (Creator option : reachableCreators()) {
            if (!option.cinemaSupported) continue;
            TextView studio = navigationButton(option.name);
            if (option.playlist.equals(creator.playlist)) studio.setTextColor(color("#FFF088"));
            studio.setOnClickListener(view -> loadCreator(option));
            LinearLayout.LayoutParams button = new LinearLayout.LayoutParams(-2, -2);
            button.setMargins(0, 0, dp(5), 0);
            studios.addView(studio, button);
        }
        if (studios.getChildCount() > 1) {
            addHorizontalStrip(movieRail, studios);
            if (phonePortrait) addGap(movieRail, 8);
        }
        addMovieFilters(creator);
        if (vaultItems.isEmpty()) {
            movieRail.addView(text("No movies match this selection.", 14, false));
            return;
        }
        LinearLayout content = new LinearLayout(this);
        if (compactTouchLayout) content.setOrientation(LinearLayout.VERTICAL);
        content.setBaselineAligned(false);
        content.setPadding(0, dp(8), 0, 0);
        int screenHeight = getResources().getConfiguration().screenHeightDp;
        int height = Math.max(106, Math.min(430, screenHeight - (screenHeight < 450 ? 270 : 318)));
        LinearLayout shelf = new LinearLayout(this);
        shelf.setOrientation(LinearLayout.VERTICAL);
        movieShelf = shelf;
        shelf.setPadding(dp(4), dp(4), dp(6), dp(8));
        if (phoneLayout) {
            shelf.setBackground(surface(new int[]{color("#111D34"), color("#100D22")}, color("#4F9CC3"), 1, 9));
            movieRail.addView(shelf, new LinearLayout.LayoutParams(-1, -2));
            growMovieShelf(creator);
            return;
        }
        ScrollView results = new ScrollView(this);
        results.setBackground(surface(new int[]{color("#111D34"), color("#100D22")}, color("#4F9CC3"), 1, 9));
        results.setFillViewport(true);
        results.setNestedScrollingEnabled(true);
        results.addView(shelf);
        content.addView(results, compactTouchLayout ? new LinearLayout.LayoutParams(-1, dp(Math.max(105, screenHeight / 3)))
                : new LinearLayout.LayoutParams(0, dp(height), 1.15f));
        movieDetails = panel();
        movieDetails.setBackground(surface(new int[]{color("#21103F"), color("#101D31"), color("#0C1124")},
                color("#2CD9F2"), 1, 10));
        ScrollView detailsScroll = new ScrollView(this);
        detailsScroll.setFillViewport(true);
        detailsScroll.setNestedScrollingEnabled(true);
        detailsScroll.addView(movieDetails);
        content.addView(detailsScroll, compactTouchLayout ? new LinearLayout.LayoutParams(-1, -2)
                : new LinearLayout.LayoutParams(0, dp(height), 1f));
        movieRail.addView(content);
        growMovieShelf(creator);
        insertMovie = null;
        movieDetails.addView(text("Select a movie to see its details.", 14, false));
    }

    private void showMovieDetails(VaultItem item) {
        insertMovie = fillMovieDetails(movieDetails, item, () -> playMovie(item));
    }

    private void showPhoneMovieDetails(VaultItem item) {
        LinearLayout details = panel();
        ScrollView scroll = new ScrollView(this);
        scroll.addView(details);
        AlertDialog dialog = new AlertDialog.Builder(this).setView(scroll)
                .setNegativeButton("Back to movies", null).create();
        fillMovieDetails(details, item, () -> {
            dialog.dismiss();
            playMovie(item);
        });
        dialog.show();
    }

    private TextView fillMovieDetails(LinearLayout details, VaultItem item, Runnable play) {
        details.removeAllViews();
        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        FrameLayout caseFrame = new FrameLayout(this);
        caseFrame.setPadding(dp(9), dp(4), dp(4), dp(6));
        caseFrame.setBackground(surface(new int[]{color("#98745F"), color("#23172E"), color("#130E21")},
                color("#B38D73"), 1, 5));
        ImageView cover = movieArtwork(item, false);
        cover.setScaleType(ImageView.ScaleType.FIT_CENTER);
        cover.setBackgroundColor(color("#0C0B1B"));
        caseFrame.addView(cover, new FrameLayout.LayoutParams(-1, -1));
        top.addView(caseFrame, new LinearLayout.LayoutParams(dp(87), dp(125)));
        LinearLayout labels = new LinearLayout(this);
        labels.setOrientation(LinearLayout.VERTICAL);
        labels.setPadding(dp(9), 0, 0, 0);
        TextView label = sectionTitle("SELECTED CASSETTE", "#63EFFF");
        label.setPadding(dp(4), 0, 0, dp(3));
        labels.addView(label);
        TextView title = text(item.title, 21, true);
        title.setTextColor(color("#FFF35E"));
        title.setPadding(dp(4), 0, 0, dp(5));
        labels.addView(title);
        if (!item.year.isEmpty()) labels.addView(text(item.year, 11, true));
        top.addView(labels, new LinearLayout.LayoutParams(0, -2, 1));
        details.addView(top);
        addGap(details, 8);
        TextView playMovie = focusButton("▶  INSERT MOVIE");
        playMovie.setContentDescription("Insert movie");
        if (phoneLayout) playMovie.setMinHeight(dp(48));
        playMovie.setGravity(Gravity.CENTER);
        playMovie.setTextColor(color("#061D17"));
        paintInsertMovie(playMovie, false);
        playMovie.setOnFocusChangeListener((button, focused) -> paintInsertMovie(button, focused));
        playMovie.setOnClickListener(v -> {
            playMenuSound();
            play.run();
        });
        details.addView(playMovie);
        if (!item.summary.isEmpty()) {
            TextView summary = text(item.summary, 12, false);
            summary.setPadding(dp(4), dp(5), dp(4), dp(4));
            details.addView(summary);
        }
        return playMovie;
    }

    private void paintInsertMovie(View button, boolean focused) {
        button.setBackground(surface(new int[]{color("#8AFFB8"), color("#27E882")},
                color(focused ? "#FFF5F9" : "#4FF093"), focused ? 3 : 1, 7));
    }

    private void growMovieShelf(Creator creator) {
        boolean moveFocus = moreMovies != null && moreMovies.isFocused();
        if (moreMovies != null) {
            movieShelf.removeView(moreMovies);
            moreMovies = null;
        }
        int start = movieShelf.getChildCount();
        int end = Math.min(start + 18, vaultItems.size());
        for (int i = start; i < end; i++) movieShelf.addView(vaultBox(vaultItems.get(i)));
        if (end < vaultItems.size() || nextMovieOffset >= 0) {
            boolean buffered = end < vaultItems.size();
            moreMovies = focusButton(buffered ? "MORE MOVIES" : "LOAD MORE MOVIES");
            moreMovies.setOnClickListener(v -> {
                if (buffered) growMovieShelf(creator);
                else loadMoviePage(creator, nextMovieOffset);
            });
            movieShelf.addView(moreMovies, new LinearLayout.LayoutParams(-1, -2));
        }
        if (moveFocus && start < movieShelf.getChildCount()) movieShelf.getChildAt(start).requestFocus();
    }

    private View vaultBox(VaultItem item) {
        return vaultBox(item, "CHANNELFORGE HOME VIDEO", view -> {
            if (phoneLayout) {
                showPhoneMovieDetails(item);
                return;
            }
            showMovieDetails(item);
            insertMovie.requestFocus();
        });
    }

    private View vaultBox(VaultItem item, String subtitle, View.OnClickListener select) {
        LinearLayout box = new LinearLayout(this);
        box.setGravity(Gravity.CENTER_VERTICAL);
        box.setPadding(dp(8), dp(4), dp(7), dp(4));
        box.setFocusable(true);
        box.setContentDescription(item.title + ", " + subtitle);
        paintTape(box, false);
        TextView brand = text("CF", 17, true);
        brand.setTypeface(Typeface.DEFAULT, Typeface.BOLD_ITALIC);
        brand.setPadding(0, 0, dp(7), 0);
        brand.setTextColor(color("#FCE0BC"));
        box.addView(brand);
        View stripe = new View(this);
        stripe.setBackgroundColor(color("#40CCEF"));
        stripe.setRotation(17f);
        LinearLayout.LayoutParams stripeLayout = new LinearLayout.LayoutParams(dp(4), dp(30));
        stripeLayout.rightMargin = dp(5);
        box.addView(stripe, stripeLayout);
        ImageView poster = movieArtwork(item, true);
        poster.setScaleType(ImageView.ScaleType.CENTER_CROP);
        poster.setBackgroundColor(color("#201528"));
        FrameLayout frame = new FrameLayout(this);
        frame.setPadding(dp(1), dp(1), dp(1), dp(1));
        frame.setBackgroundColor(color("#CE7BAD"));
        frame.addView(poster, new FrameLayout.LayoutParams(-1, -1));
        box.addView(frame, new LinearLayout.LayoutParams(dp(51), dp(32)));
        LinearLayout labels = new LinearLayout(this);
        labels.setOrientation(LinearLayout.VERTICAL);
        labels.setPadding(dp(7), 0, dp(4), 0);
        TextView title = text(item.title, 15, true);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD_ITALIC);
        title.setSingleLine(true);
        title.setEllipsize(android.text.TextUtils.TruncateAt.END);
        title.setPadding(0, 0, 0, 0);
        labels.addView(title);
        TextView line = text(subtitle, 9, true);
        line.setSingleLine(true);
        line.setTextColor(color("#CFBDD5"));
        line.setLetterSpacing(.11f);
        line.setPadding(0, 0, 0, 0);
        labels.addView(line);
        box.addView(labels, new LinearLayout.LayoutParams(0, -2, 1));
        if (!item.year.isEmpty()) {
            TextView year = text(item.year, 11, true);
            year.setPadding(dp(3), dp(2), dp(3), dp(2));
            year.setRotation(-7f);
            year.setBackground(surface(new int[]{color("#B13932"), color("#7E282B")}, color("#E19177"), 1, 3));
            LinearLayout.LayoutParams yearLayout = new LinearLayout.LayoutParams(-2, -2);
            yearLayout.rightMargin = dp(7);
            box.addView(year, yearLayout);
        }
        TextView format = text("VHS", 10, true);
        format.setPadding(dp(3), dp(3), dp(3), dp(3));
        format.setTextColor(color("#F4D3A9"));
        format.setBackground(surface(new int[]{color("#221A25"), color("#171421")}, color("#DDB892"), 1, 3));
        box.addView(format);
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-1, dp(phoneLayout ? 52 : 42));
        layout.setMargins(0, 0, 0, dp(5));
        box.setLayoutParams(layout);
        box.setOnFocusChangeListener((view, focused) -> {
            if (focused) playMenuSound();
            boolean motion = motionEnabled();
            view.animate().translationY(focused && motion ? -dp(2) : 0)
                    .setDuration(motion ? 160 : 0).start();
            view.setTranslationZ(focused ? dp(2) : 0);
            paintTape(view, focused);
        });
        box.setOnClickListener(view -> {
            playMenuSound();
            select.onClick(view);
        });
        return box;
    }

    private ImageView movieArtwork(VaultItem item, boolean thumbnail) {
        return new ImageView(this) {
            private final android.graphics.Rect visible = new android.graphics.Rect();
            private boolean requested;

            @Override protected void onDraw(android.graphics.Canvas canvas) {
                super.onDraw(canvas);
                if (requested || isDestroyed() || item.poster.isEmpty() && item.fullPoster.isEmpty()
                        && (!thumbnail || item.backdrop.isEmpty()) || !getLocalVisibleRect(visible)) return;
                requested = true;
                String art = thumbnail && !item.backdrop.isEmpty() ? item.backdrop : item.poster;
                // Cassette windows are only about 100 physical pixels wide.
                // Older Studios already support this small rendition too.
                if (thumbnail && art.contains("/api/plex/image?")) art = art.replace("size=backdrop", "size=mini");
                final String artworkAddress = art;
                Bitmap cached = posters.get(art);
                if (cached != null) {
                    post(() -> { if (isAttachedToWindow()) setImageBitmap(cached); });
                } else {
                    movieCoverLoader.execute(() -> {
                        Bitmap loaded = posterBitmap(artworkAddress);
                        updatePoster(loaded == null ? moviePoster(item) : loaded, this);
                    });
                }
            }
        };
    }

    private void paintTape(View row, boolean focused) {
        Drawable texture = getDrawable(R.drawable.cinema_spine);
        if (texture instanceof BitmapDrawable) ((BitmapDrawable) texture).setGravity(Gravity.FILL);
        GradientDrawable border = surface(new int[]{color("#2825213C"), color("#240B071E")},
                color(focused ? "#FF67E3" : "#B38D7A"), focused ? 2 : 1, 6);
        row.setBackground(new LayerDrawable(new Drawable[]{texture, border}));
    }

    private final class FocusBookmark {
        private final View root;
        private final Object tag;
        private final List<Integer> path = new ArrayList<>();
        private final boolean owned;
        FocusBookmark(View root) {
            this.root = root;
            View focus = getCurrentFocus();
            tag = focus == null ? null : focus.getTag();
            View cursor = focus;
            while (cursor != null && cursor != root && cursor.getParent() instanceof ViewGroup) {
                ViewGroup parent = (ViewGroup) cursor.getParent();
                path.add(0,parent.indexOfChild(cursor));
                cursor = parent;
            }
            owned = root != null && cursor == root;
        }
        void restore() {
            if (!tvTheme || !owned || root == null || !root.isAttachedToWindow()) return;
            View target = tag instanceof String ? root.findViewWithTag(tag) : null;
            if (target == null) {
                target = root;
                for (int index : path) {
                    if (!(target instanceof ViewGroup)) { target = null; break; }
                    ViewGroup group = (ViewGroup) target;
                    if (index >= group.getChildCount()) { target = null; break; }
                    target = group.getChildAt(index);
                }
            }
            if (target != null && target.isFocusable() && target.getVisibility() == View.VISIBLE) target.requestFocus();
        }
    }

    private void loadPoster(String address, ImageView poster) {
        updatePoster(posterBitmap(address), poster);
    }

    private void updatePoster(Bitmap image, ImageView poster) {
        if (image != null) runOnUiThread(() -> {
            if (poster.isAttachedToWindow()) poster.setImageBitmap(image);
        });
    }

    private Bitmap moviePoster(VaultItem movie) {
        Bitmap image = posterBitmap(movie.poster);
        if (image == null && !movie.poster.equals(movie.fullPoster)) {
            image = posterBitmap(movie.fullPoster);
            if (image != null) posters.put(movie.poster, image);
        }
        return image;
    }

    private Bitmap posterBitmap(String address) {
        return posterBitmap(address, false);
    }

    private Bitmap posterBitmap(String address, boolean fullArtwork) {
        if (address.isEmpty()) return null;
        address = sizedArtwork(address, fullArtwork);
        final String downloadAddress = address;
        String cacheKey = fullArtwork ? "full\n" + address : address;
        Bitmap cached = posters.get(cacheKey);
        if (cached != null) return cached;
        FutureTask<Bitmap> download = new FutureTask<>(() -> downloadArtwork(downloadAddress, cacheKey, fullArtwork));
        FutureTask<Bitmap> existing = artworkPending.putIfAbsent(cacheKey, download);
        try {
            if (existing != null) return existing.get();
            download.run();
            return download.get();
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            return null;
        } catch (ExecutionException failed) {
            return null;
        } finally {
            if (existing == null) artworkPending.remove(cacheKey, download);
        }
    }

    private Bitmap downloadArtwork(String address, String cacheKey, boolean fullArtwork) {
        Bitmap cached = posters.get(cacheKey);
        if (cached != null) return cached;
        HttpURLConnection connection = null;
        try {
            URL url = new URL(address);
            if (!"https".equals(url.getProtocol())) return null;
            byte[] data = artworkStore.read(address);
            boolean downloaded = data == null;
            if (downloaded) {
                connection = (HttpURLConnection) url.openConnection();
                connection.setConnectTimeout(4000);
                connection.setReadTimeout(5000);
                connection.setRequestProperty("User-Agent", "ChannelForge-TV/" + BuildConfig.VERSION_NAME);
                connection.setRequestProperty("Accept", "image/jpeg, image/png, image/webp, image/*");
                if (connection.getResponseCode() != 200) return null;
                String type = connection.getContentType();
                if (type == null || !type.toLowerCase(Locale.US).startsWith("image/")) return null;
                try (InputStream input = connection.getInputStream()) { data = ArtworkStore.readBounded(input); }
            }
            BitmapFactory.Options bounds = new BitmapFactory.Options();
            bounds.inJustDecodeBounds = true;
            BitmapFactory.decodeByteArray(data, 0, data.length, bounds);
            if (bounds.outWidth <= 0 || bounds.outHeight <= 0) {
                if (!downloaded) { artworkStore.remove(address);return downloadArtwork(address,cacheKey,fullArtwork); }
                return null;
            }
            BitmapFactory.Options options = new BitmapFactory.Options();
            options.inSampleSize = 1;
            int target = fullArtwork ? 960 : 480;
            while (Math.max(bounds.outWidth, bounds.outHeight) / options.inSampleSize > target * 2)
                options.inSampleSize *= 2;
            Bitmap image = BitmapFactory.decodeByteArray(data, 0, data.length, options);
            if (image != null) {
                posters.put(cacheKey, image);
                if (downloaded) artworkStore.put(address, data);
            }
            return image;
        } catch (Exception ignored) {
        } finally {
            if (connection != null) connection.disconnect();
        }
        return null;
    }

    private String sizedArtwork(String address, boolean fullArtwork) {
        if (fullArtwork || !address.contains("/api/plex/image?")) return address;
        Uri uri = Uri.parse(address);
        String size = uri.getQueryParameter("size");
        if ("mini".equals(size) || "tile".equals(size) || "poster".equals(size)) return address;
        Uri.Builder sized = uri.buildUpon().clearQuery();
        for (String key : uri.getQueryParameterNames()) {
            if (!"size".equals(key)) for (String value : uri.getQueryParameters(key)) sized.appendQueryParameter(key, value);
        }
        return sized.appendQueryParameter("size", "poster").build().toString();
    }

    private ImageView visibleArtwork(String address) {
        return new ImageView(this) {
            private final android.graphics.Rect visible = new android.graphics.Rect();
            private boolean requested;
            private int attempts;
            @Override protected void onDraw(android.graphics.Canvas canvas) {
                super.onDraw(canvas);
                if (requested || attempts >= 2 || isDestroyed() || !getLocalVisibleRect(visible)) return;
                requested = true;
                attempts++;
                posterLoader.execute(() -> {
                    if (!isAttachedToWindow()) return;
                    Bitmap loaded = posterBitmap(address);
                    runOnUiThread(() -> {
                        if (!isAttachedToWindow()) return;
                        if (loaded != null) setImageBitmap(loaded);
                        else postDelayed(() -> { requested = false; invalidate(); }, 1500);
                    });
                });
            }
        };
    }

    private void selectUpdate() {
        checkUpdates(true);
    }

    private void showUpdateNotes() {
        boolean available = pendingUpdate != null;
        AlertDialog.Builder dialog = new AlertDialog.Builder(this)
                .setTitle("What's new in v" + (available ? pendingUpdate.version : BuildConfig.VERSION_NAME))
                .setMessage(latestUpdateNotes.isEmpty() ? "Playback and reliability improvements." : latestUpdateNotes);
        dialog.setNeutralButton("Diagnostics", (box, which) -> showDiagnostics());
        if (available) dialog.setNegativeButton("Later", null)
                .setPositiveButton("Install update", (box, which) -> installSelectedUpdate());
        else dialog.setPositiveButton("Done", null);
        dialog.show();
    }

    private void installSelectedUpdate() {
        if (updateBusy || pendingUpdate == null) return;
        if (canInstallUpdates()) {
            downloadUpdate();
        } else {
            new AlertDialog.Builder(this)
                    .setTitle("Allow ChannelForge TV to install updates")
                    .setMessage("In Fire TV settings, turn on Install Unknown Apps for ChannelForge TV. Then return here to install the update.")
                    .setNegativeButton("Cancel", null)
                    .setPositiveButton("Open settings", (dialog, which) -> openInstallSettings())
                    .show();
        }
    }

    private boolean canInstallUpdates() {
        return Build.VERSION.SDK_INT < 26 || getPackageManager().canRequestPackageInstalls();
    }

    private void openInstallSettings() {
        try {
            Intent settings = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:" + getPackageName()));
            startActivityForResult(settings, INSTALL_SETTINGS_REQUEST);
        } catch (ActivityNotFoundException | SecurityException unsupported) {
            showBanner("Open Fire TV Settings → My Fire TV → Developer Options → Install Unknown Apps. Allow ChannelForge TV, then select Updates again.");
        }
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == EXPORT_REPORT) {
            String report = pendingReport;
            pendingReport = null;
            if (resultCode == RESULT_OK && data != null && data.getData() != null && report != null) {
                try (OutputStream out = getContentResolver().openOutputStream(data.getData(), "wt")) {
                    if (out == null) throw new IOException("No output stream");
                    out.write(report.getBytes(StandardCharsets.UTF_8));
                    Toast.makeText(this, "Playback report saved.", Toast.LENGTH_SHORT).show();
                } catch (IOException | SecurityException e) {
                    Toast.makeText(this, "Could not write the playback report.", Toast.LENGTH_LONG).show();
                }
            }
            return;
        }
        if (requestCode != INSTALL_SETTINGS_REQUEST || pendingUpdate == null || updateBusy) return;
        if (canInstallUpdates()) downloadUpdate();
        else showBanner("Allow ChannelForge TV to install unknown apps, then select Updates again.");
    }

    private void checkUpdates(boolean requested) {
        if (updateBusy) return;
        updateBusy = true;
        updateLoader.execute(() -> {
            try {
                StringBuilder notes = new StringBuilder();
                FireTvUpdate release = FireTvUpdate.latest(notes);
                runOnUiThread(() -> {
                    if (isDestroyed()) return;
                    pendingUpdate = release;
                    latestUpdateNotes = notes.toString();
                    finishUpdate("");
                    if (requested) showUpdateNotes();
                });
            } catch (Exception error) {
                runOnUiThread(() -> {
                    if (isDestroyed()) return;
                    updateBusy = false;
                    updateButton.setText(installedVersionLabel());
                    if (requested) showBanner("Could not check for updates. Select Updates to try again.");
                });
            }
        });
    }

    private void downloadUpdate() {
        FireTvUpdate release = pendingUpdate;
        updateBusy = true;
        updateButton.setText("DOWNLOADING UPDATE…");
        updateLoader.execute(() -> {
            try {
                int session = release.stage(getApplicationContext(), percent -> runOnUiThread(() -> {
                    if (!isDestroyed()) updateButton.setText(percent == 100 ? "VERIFYING UPDATE…"
                            : "DOWNLOADING  •  " + percent + "%");
                }));
                runOnUiThread(() -> {
                    if (isDestroyed() || isFinishing()) {
                        abandonUpdate(session);
                        return;
                    }
                    updateSession = session;
                    updateButton.setText("UPDATE READY");
                    commitUpdate();
                });
            } catch (Exception error) {
                String message = error instanceof IOException ? error.getMessage()
                        : "Could not prepare the update. Select Updates to try again.";
                runOnUiThread(() -> {
                    if (!isDestroyed()) finishUpdate(message);
                });
            }
        });
    }

    private void commitUpdate() {
        if (!resumed || updateSession < 0 || sessionCommitted) return;
        PackageInstaller installer = getPackageManager().getPackageInstaller();
        Intent callback = new Intent(UPDATE_RESULT).setPackage(getPackageName());
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_MUTABLE;
        PendingIntent result = PendingIntent.getBroadcast(this, updateSession, callback, flags);
        try (PackageInstaller.Session session = installer.openSession(updateSession)) {
            session.commit(result.getIntentSender());
            sessionCommitted = true;
        } catch (IOException | RuntimeException error) {
            abandonUpdate(updateSession);
            finishUpdate("Fire TV could not open the update installer. Try again.");
        }
    }

    private void openInstallConfirmation() {
        if (!resumed || installConfirmation == null) return;
        Intent confirmation = installConfirmation;
        installConfirmation = null;
        try {
            updateButton.setText("CONFIRM INSTALL");
            startActivity(confirmation);
            installerOpened = true;
        } catch (ActivityNotFoundException | SecurityException error) {
            abandonUpdate(updateSession);
            finishUpdate("Fire TV could not open its installation prompt. Try again.");
        }
    }

    private void abandonUpdate(int sessionId) {
        try {
            getPackageManager().getPackageInstaller().abandonSession(sessionId);
        } catch (RuntimeException ignored) {
            // The installer can already have closed the session.
        }
    }

    private void finishUpdate(String message) {
        updateBusy = sessionCommitted = installerOpened = false;
        updateSession = -1;
        installConfirmation = null;
        updateButton.setText(installedVersionLabel());
        if (resumed && guideVisible && !message.isEmpty()) showBanner(message);
    }

    private void scheduleLive(long delay) {
        video.removeCallbacks(continueLive);
        video.removeCallbacks(upcomingProgram);
        video.removeCallbacks(liveProgramBoundary);
        video.postDelayed(continueLive, delay);
    }

    private void retuneAtBoundary() {
        if (tunedChannel == null || guideVisible) return;
        showBuffering("Loading the next program…", true);
        scheduleLive(Math.max(350, tunedProgramEnd - System.currentTimeMillis() + 200));
    }

    private void trackLiveProgram() {
        video.removeCallbacks(upcomingProgram);
        video.removeCallbacks(liveProgramBoundary);
        long previousEnd = tunedProgramEnd;
        tunedProgramEnd = 0;
        hasUpcomingProgram = false;
        long now = System.currentTimeMillis();
        if (tunedChannel == null || tunedChannel.programs == null) return;
        for (int i = 0; i < tunedChannel.programs.length(); i++) {
            JSONObject program = tunedChannel.programs.optJSONObject(i);
            if (program == null) continue;
            long start = guideTimeMillis(program, "start");
            long end = guideTimeMillis(program, "stop");
            if (start <= now && now < end) {
                tunedProgramEnd = end;
                if (previousEnd != end) {
                    upcomingDue = false;
                    upcomingShown = false;
                }
                video.postDelayed(liveProgramBoundary, end - now + 1700);
                if (i + 1 < tunedChannel.programs.length()) {
                    hasUpcomingProgram = true;
                    long lead = Math.min(45_000L, (end - start) / 3);
                    if (!upcomingShown) video.postDelayed(upcomingProgram, Math.max(100L, end - now - lead));
                }
                return;
            }
        }
    }

    private void showUpcomingIfPlaying() {
        if (!upcomingDue || upcomingShown || !hasUpcomingProgram || guideVisible
                || tunedChannel == null || !renderedFrame || !player.isPlaying()) return;
        String next = currentAndNext(tunedChannel)[1];
        if (next.isEmpty()) return;
        upcomingShown = true;
        transitionAt = tunedProgramEnd;
        transitionTitle = next;
        if (liveControlsVisible()) refreshLiveControls();
    }

    private void refreshOnAirGuide(Channel channel) {
        if (channel.guideUrl.isEmpty()) return;
        studioLoader.execute(() -> {
            try {
                for (Channel updated : parseOnlineChannels(get(channel.guideUrl), channel.guideUrl)) {
                    if (!channel.url.equals(updated.url)) continue;
                    runOnUiThread(() -> {
                        if (isFinishing() || isDestroyed() || tunedChannel != channel || guideVisible) return;
                        channel.programs = updated.programs;
                        trackLiveProgram();
                        if (player.isPlaying()) showChannelBanner(channel);
                    });
                    break;
                }
            } catch (Exception ignored) {}
        });
    }

    private void waitForPlayback() {
        playbackFailed = false;
        video.removeCallbacks(resetPlaybackRetries);
        if (playbackWaiting) return;
        playbackWaiting = true;
        long timeout = tunedChannel == null ? 24_000L : (liveRetries == 0 ? 12_000L : 16_000L);
        video.postDelayed(playbackDeadline, timeout);
    }

    private void clearPlaybackDeadline() {
        playbackWaiting = false;
        video.removeCallbacks(playbackDeadline);
    }

    private long finishRebuffer() {
        video.removeCallbacks(lowerQuality);
        long stalledFor = rebufferStarted == 0 ? 0 : SystemClock.elapsedRealtime() - rebufferStarted;
        totalRebufferMs += stalledFor;
        rebufferStarted = 0;
        return stalledFor;
    }

    private boolean liveStallsRepeated() {
        long now = SystemClock.elapsedRealtime();
        while (!recentLiveStalls.isEmpty() && now - recentLiveStalls.peekFirst() >= 30_000) recentLiveStalls.removeFirst();
        recentLiveStalls.addLast(now);
        return recentLiveStalls.size() >= 3;
    }

    private void setBitrateCap(int value) {
        if (temporaryBitrateCap == value) return;
        temporaryBitrateCap = value;
        refreshVideoQuality();
    }

    private void refreshVideoQuality() {
        player.setTrackSelectionParameters(player.getTrackSelectionParameters().buildUpon()
                .setMaxVideoSize(viewerQuality.width, viewerQuality.height)
                .setMaxVideoBitrate(Math.min(viewerQuality.bitrate, temporaryBitrateCap)).build());
    }

    private void buildLiveControls(FrameLayout root) {
        liveControls = new LinearLayout(this);
        liveControls.setGravity(Gravity.CENTER_VERTICAL);
        liveControls.setPadding(dp(14), dp(9), dp(12), dp(9));
        liveControls.setBackground(surface(new int[]{color("#F2111B30"), color("#F223183D")}, color("#27DFF5"), 1, 12));

        LinearLayout info = new LinearLayout(this);
        info.setOrientation(LinearLayout.VERTICAL);
        info.setPadding(0, 0, dp(14), 0);
        liveControlChannel = text("", 12, true);
        liveControlChannel.setTextColor(color("#59F3FF"));
        liveControlProgram = text("", 19, true);
        liveControlProgram.setTextColor(color("#FFF25D"));
        liveControlNext = text("", 11, false);
        for (TextView label : new TextView[]{liveControlChannel, liveControlProgram, liveControlNext}) {
            label.setSingleLine(true);
            label.setEllipsize(TextUtils.TruncateAt.END);
            label.setPadding(0, dp(2), 0, dp(2));
        }
        info.addView(liveControlChannel);
        info.addView(liveControlProgram);
        liveControlProgress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        liveControlProgress.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        liveControlProgress.setMax(1000);
        liveControlProgress.setProgressTintList(android.content.res.ColorStateList.valueOf(color("#30E9EF")));
        info.addView(liveControlProgress, new LinearLayout.LayoutParams(-1, dp(5)));
        info.addView(liveControlNext);
        liveControls.addView(info, new LinearLayout.LayoutParams(0, -2, 1));

        liveControlQuality = liveControl("Quality", this::choosePlaybackQuality);
        TextView up = liveControl("▲  CH", () -> play(channelIndex + 1));
        up.setContentDescription("Channel up");
        TextView down = liveControl("▼  CH", () -> play(channelIndex - 1));
        down.setContentDescription("Channel down");
        TextView guideButton = liveControl("☰  Guide", this::openGuideFromLive);
        guideButton.setContentDescription("Open Live TV Guide");
        TextView[] buttons = {liveControlQuality, up, down, guideButton};
        for (int index = 0; index < buttons.length; index++) {
            buttons[index].setNextFocusLeftId(buttons[Math.max(0, index - 1)].getId());
            buttons[index].setNextFocusRightId(buttons[Math.min(buttons.length - 1, index + 1)].getId());
        }
        liveControls.setVisibility(View.GONE);
        FrameLayout.LayoutParams placement = new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        placement.setMargins(dp(32), 0, dp(32), dp(28));
        root.addView(liveControls, placement);
    }

    private TextView liveControl(String label, Runnable action) {
        TextView button = focusButton(label);
        button.setId(View.generateViewId());
        button.setFocusableInTouchMode(true);
        button.setGravity(Gravity.CENTER);
        button.setSingleLine(true);
        button.setMinHeight(dp(42));
        button.setOnClickListener(view -> action.run());
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(-2, -2);
        size.setMarginStart(dp(6));
        liveControls.addView(button, size);
        return button;
    }

    private boolean liveControlsVisible() {
        return liveControls != null && liveControls.getVisibility() == View.VISIBLE;
    }

    private void refreshLiveControls() {
        Channel channel = tunedChannel;
        long now = System.currentTimeMillis();
        JSONObject program = programAt(channel, now);
        List<JSONObject> next = upcomingPrograms(channel, now);
        liveControlChannel.setText("LIVE NOW  ·  CH " + displayNumber(channel, channelIndex) + "  ·  " + channel.name);
        liveControlProgram.setText(program == null ? channel.name : program.optString("title", channel.name));
        liveControlNext.setText(next.isEmpty() ? "Back closes controls" : "UP NEXT  ·  " + next.get(0).optString("title"));
        liveControlProgress.setVisibility(program == null ? View.GONE : View.VISIBLE);
        if (program != null) {
            long start = guideTimeMillis(program, "start"), end = guideTimeMillis(program, "stop");
            liveControlProgress.setProgress((int) (1000 * (now - start) / Math.max(1, end - start)));
        }
        liveControlQuality.setText("Quality  ·  " + viewerQuality.label);
    }

    private void showLiveControls() {
        bannerPanel.removeCallbacks(hideBanner);
        bannerPanel.setVisibility(View.GONE);
        liveControls.setVisibility(View.VISIBLE);
        liveControlQuality.requestFocus();
        liveControls.removeCallbacks(liveControlClock);
        liveControlClock.run();
        armLiveControlsHide();
    }

    private void armLiveControlsHide() {
        liveControls.removeCallbacks(hideIdleLiveControls);
        if (liveControlsVisible()) liveControls.postDelayed(hideIdleLiveControls, 4000);
    }

    @Override public void onUserInteraction() {
        super.onUserInteraction();
        if (liveControlsVisible()) armLiveControlsHide();
    }

    private void hideLiveControls() {
        if (!liveControlsVisible()) return;
        liveControls.removeCallbacks(liveControlClock);
        liveControls.removeCallbacks(hideIdleLiveControls);
        liveControls.setVisibility(View.GONE);
        if (!guideVisible) video.requestFocus();
    }

    private void openGuideFromLive() {
        Channel previous = tunedChannel;
        returnToGuide();
        if (activePage != Page.LIVE) openPage(Page.LIVE);
        View watch = previous == null || liveRail == null ? null : liveRail.findViewWithTag("compact-watch:" + previous.url);
        if (watch != null) watch.requestFocus();
        else navButtons.get(Page.LIVE).requestFocus();
    }

    private void choosePlaybackQuality() {
        PlaybackQuality[] qualities = PlaybackQuality.values();
        String[] labels = new String[qualities.length];
        for (int i = 0; i < qualities.length; i++) labels[i] = qualities[i].label + " · " + qualities[i].description;
        AlertDialog qualityDialog = new AlertDialog.Builder(this).setTitle("Playback quality")
                .setSingleChoiceItems(labels, viewerQuality.ordinal(), (dialog, which) -> {
                            viewerQuality = qualities[which];
                            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt("playback_quality_cap", viewerQuality.bitrate).apply();
                            refreshVideoQuality();
                            if (liveControlsVisible() && tunedChannel != null) refreshLiveControls();
                            dialog.dismiss();
                        }).setNegativeButton("Cancel", null).create();
        qualityDialog.setOnDismissListener(dialog -> {
            if (liveControlsVisible()) liveControlQuality.post(() -> {
                if (liveControlsVisible()) liveControlQuality.requestFocus();
            });
        });
        qualityDialog.show();
    }

    private void lowerQualityDuringStall() {
        Format playing = player.getVideoFormat();
        if (playing == null || rebufferStarted == 0 || guideVisible || recovering || !player.getPlayWhenReady()) return;
        int limit = Math.min(playing.bitrate, Math.min(viewerQuality.bitrate, temporaryBitrateCap));
        int lower = 0;
        for (Tracks.Group group : player.getCurrentTracks().getGroups()) {
            if (group.getType() != C.TRACK_TYPE_VIDEO) continue;
            for (int i = 0; i < group.length; i++) {
                int rate = group.getTrackFormat(i).bitrate;
                if (group.isTrackSupported(i) && rate > lower && rate < limit) lower = rate;
            }
        }
        if (lower > 0) setBitrateCap(lower);
    }

    private void hidePlaybackBuffer() {
        clearPlaybackDeadline();
        bufferPanel.setVisibility(View.GONE);
        if (player.isPlaying()) {
            video.removeCallbacks(resetPlaybackRetries);
            video.postDelayed(resetPlaybackRetries, 30000);
        }
    }

    private static boolean standardHttps(Uri address) {
        return "https".equalsIgnoreCase(address.getScheme()) && address.getUserInfo() == null
                && (address.getPort() == -1 || address.getPort() == 443)
                && address.getHost() != null
                && address.getHost().matches("[a-zA-Z0-9-]+(?:\\.[a-zA-Z0-9-]+)*\\.[a-zA-Z][a-zA-Z0-9-]*");
    }

    private Uri preferredPlayback(Uri fallback, boolean live) {
        if (skipPreferredRelay || !standardHttps(fallback)) return fallback;
        Creator source = live && tunedChannel != null ? studioFor(tunedChannel)
                : activeMovie == null ? null : studioById(activeMovie.studioId);
        if (source == null) return fallback;
        Uri registered = Uri.parse(source.playlist);
        if (!standardHttps(registered) || !fallback.getHost().equalsIgnoreCase(registered.getHost())) return fallback;
        String preferred = source.playbackOrigin;
        if (!BuildConfig.PLAYBACK_RELAY_ROUTE.isEmpty()) {
            String[] route = BuildConfig.PLAYBACK_RELAY_ROUTE.split("=", 2);
            if (route[0].equalsIgnoreCase(registered.getHost())) preferred = "https://" + route[1];
        }
        Uri relay = Uri.parse(preferred);
        if (!standardHttps(relay) || relay.getQuery() != null || relay.getFragment() != null
                || !(relay.getPath() == null || relay.getPath().isEmpty() || "/".equals(relay.getPath()))
                || relay.getHost().equalsIgnoreCase(fallback.getHost())) return fallback;
        return fallback.buildUpon().encodedAuthority(relay.getEncodedAuthority()).build();
    }

    private void startStream(String url, boolean live) {
        renderedFrame = false;
        recentLiveStalls.clear();
        lastFrameChange = SystemClock.elapsedRealtime();
        lastFrameCount = -1;
        video.removeCallbacks(watchdog);
        video.postDelayed(watchdog, 2000);
        video.removeCallbacks(resetPlaybackRetries);
        Uri fallback = Uri.parse(url);
        Uri input = preferredPlayback(fallback, live);
        String host = input.getHost();
        deliveryPath = host == null ? "unknown" : host.equals("channelforge-vps.tailb58ce4.ts.net") ? "managed-vps" :
                host.endsWith(".lhr.life") ? "legacy-tunnel" :
                host.equals("localhost") || host.equals("127.0.0.1") || host.equals("[::1]") ? "local" : "direct";
        usingPreferredRelay = !input.equals(fallback);
        if (usingPreferredRelay) android.util.Log.i("ChannelForgePlayback", "Using preferred media relay");
        movieActivityUrl = "";
        liveDepartureUrl = "";
        movieActivityAt = 0;
        String path = input.getPath();
        if (live && path != null) {
            java.util.regex.Matcher tune = LIVE_DEPARTURE_PATH.matcher(path);
            if (tune.matches()) {
                String scope = tune.group(1) == null ? "" : tune.group(1);
                liveDepartureUrl = input.buildUpon().path(scope + "/api/public/origin").clearQuery().fragment(null)
                        .appendQueryParameter("leaving", tune.group(2) == null ? tune.group(3) : tune.group(2))
                        .appendQueryParameter("viewer", viewerLease).build().toString();
            }
        }
        if (!live && path != null) {
            java.util.regex.Matcher movie = MOVIE_ACTIVITY_PATH.matcher(path);
            if (movie.matches()) {
                String scope = movie.group(1) == null ? "" : movie.group(1);
                movieActivityUrl = input.buildUpon().path(scope + "/api/public/origin").clearQuery().fragment(null)
                        .appendQueryParameter("viewing", movie.group(2)).appendQueryParameter("viewer", viewerLease)
                        .build().toString();
            }
        }
        if (path != null) path = STUDIO_SLOT_PATH.matcher(path).replaceFirst("");
        if (path != null && (path.startsWith("/broadcast/") || path.startsWith("/live/") || path.startsWith("/vault/"))) {
            input = input.buildUpon().appendQueryParameter("viewer", viewerLease).build();
        }
        MediaItem.Builder media = new MediaItem.Builder().setUri(input).setMediaId(viewerLease).setMimeType(MimeTypes.APPLICATION_M3U8);
        if (live) {
            media.setLiveConfiguration(new MediaItem.LiveConfiguration.Builder().setTargetOffsetMs(20000).build());
            player.setMediaItem(media.build());
        } else {
            player.setMediaItem(media.build(), resumePosition);
        }
        player.setPlayWhenReady(live);
        player.prepare();
    }

    private void beginTune() {
        releaseLiveViewer();
        ++playGeneration;
        viewerLease = UUID.randomUUID().toString().replace("-", "");
        recentEvents.clear();
        recovering = false;
        usingPreferredRelay = skipPreferredRelay = false;
        finishRebuffer();
        totalRebufferMs = rebufferCount = 0;
        setBitrateCap(Integer.MAX_VALUE);
        totalRetries = liveRetries = movieRetries = lastErrorCode = lastHttpCode = 0;
        lastHttpResource = null;
        segmentLoads = segmentErrors = manifestErrors = 0;
        segmentLoadMs = segmentLoadBytes = slowestSegmentMs = slowestManifestMs = 0;
        relayCacheHits = relayCacheMisses = 0;
        slowestRelayUpstreamMs = slowestStudioResponseMs = -1;
        resumePosition = 0;
        lastReason = "none";
        tuneStarted = SystemClock.elapsedRealtime();
        firstFrameMs = -1;
    }

    private static String responseHeader(Map<String, List<String>> headers, String name) {
        for (Map.Entry<String, List<String>> entry : headers.entrySet()) {
            if (name.equalsIgnoreCase(entry.getKey()) && entry.getValue() != null && !entry.getValue().isEmpty())
                return entry.getValue().get(0);
        }
        return "";
    }

    private void recordDeliveryHeaders(Map<String, List<String>> headers) {
        if ("vps".equals(responseHeader(headers, "X-ChannelForge-Relay"))) deliveryPath = "managed-vps";
        String cache = responseHeader(headers, "X-ChannelForge-Cache");
        if ("HIT".equals(cache) || "STALE".equals(cache) || "UPDATING".equals(cache) || "REVALIDATED".equals(cache)) {
            relayCacheHits++;
            return; // Cached headers describe an earlier Studio fetch.
        }
        if ("MISS".equals(cache) || "EXPIRED".equals(cache) || "BYPASS".equals(cache)) relayCacheMisses++;
        String upstream = responseHeader(headers, "X-ChannelForge-Upstream-Header-Time");
        String studio = responseHeader(headers, "X-ChannelForge-Studio-Response-Ms");
        if (upstream.matches("[0-9]{1,3}\\.[0-9]{3}"))
            slowestRelayUpstreamMs = Math.max(slowestRelayUpstreamMs, Math.round(Double.parseDouble(upstream) * 1000));
        if (studio.matches("[0-9]{1,6}"))
            slowestStudioResponseMs = Math.max(slowestStudioResponseMs, Long.parseLong(studio));
    }

    private void recover(String reason) {
        recover(reason, false);
    }

    private void recover(String reason, boolean deadlineExpired) {
        if (guideVisible || ejectingTape || playbackFailed || recovering) return;
        recovering = true;
        updatePlaybackScreenAwake();
        finishRebuffer();
        clearPlaybackDeadline();
        video.removeCallbacks(continueLive);
        video.removeCallbacks(resetPlaybackRetries);
        video.removeCallbacks(watchdog);
        video.removeCallbacks(liveProgramBoundary);
        video.removeCallbacks(upcomingProgram);
        lastReason = reason;
        if (recentEvents.size() == 16) recentEvents.removeFirst();
        recentEvents.addLast(System.currentTimeMillis() + " " + reason + " (HTTP " + lastHttpCode + ")");
        if (activeMovie != null && (renderedFrame || player.getCurrentPosition() > 0))
            resumePosition = Math.max(0, player.getCurrentPosition());
        int generation = ++playGeneration;
        if (activeMovie != null) clearCassette();
        player.stop();
        final Channel channel = tunedChannel;
        final VaultItem film = activeMovie;
        if (usingPreferredRelay) {
            usingPreferredRelay = false;
            skipPreferredRelay = true;
            totalRetries++;
            android.util.Log.i("ChannelForgePlayback", "Preferred relay unavailable; using registered media route");
            resumeAfterRecovery(channel, film);
            return;
        }
        int attempt = channel != null ? ++liveRetries : ++movieRetries;
        final Creator source = channel == null && film != null && !film.studioId.isEmpty()
                ? studioById(film.studioId) : channel == null ? currentStudio : studioById(channel.studioId);
        final String studioId = source != null ? source.id : film != null ? film.studioId : channel != null ? channel.studioId : "";
        if (attempt > 3) {
            failRecovery(reason);
            return;
        }
        totalRetries++;
        showBuffering(reason + ". Reconnecting (" + attempt + "/3)…", true);
        boolean refreshRoute = attempt > 1 || lastHttpCode == 404 || lastHttpCode == 410
                || lastHttpCode == 502 || lastHttpCode == 504;
        video.postDelayed(() -> {
            if (generation != playGeneration || guideVisible || isDestroyed()) return;
            if (!refreshRoute || (source == null && studioId.isEmpty())) {
                resumeAfterRecovery(channel, film);
                return;
            }
            // Retry the known route if catalog I/O or queued studio work takes too long.
            Runnable routeDeadline = () -> {
                if (generation == playGeneration && !guideVisible && !isDestroyed()) {
                    ++playGeneration;
                    resumeAfterRecovery(channel, film);
                }
            };
            video.postDelayed(routeDeadline, 8000);
            recoveryLoader.execute(() -> {
                String updatedUrl = "";
                Channel fresh = null;
                try {
                    Creator origin = source;
                    try {
                        for (Creator entry : parseCreators(new JSONObject(get(BuildConfig.DIRECTORY_URL)))) {
                            if (studioId.equals(entry.id)) { origin = entry; break; }
                        }
                    } catch (Exception unavailable) {
                        android.util.Log.w("ChannelForgePlayback", "Directory unavailable during route refresh");
                    }
                    if (channel != null && origin != null && !origin.channelStatus.isEmpty()) {
                        Uri status = Uri.parse(origin.channelStatus);
                        String address = status.buildUpon().appendQueryParameter("guide", "extended").build().toString();
                        for (Channel row : parseOnlineChannels(get(address), address)) {
                            if ((!channel.id.isEmpty() && channel.id.equals(row.id)) || channel.url.equals(row.url)) {
                                row.guideUrl = status.buildUpon().appendQueryParameter("guide", "extended").build().toString();
                                fresh = row;
                                break;
                            }
                        }
                    } else if (film != null && origin != null && !origin.vault.isEmpty()) {
                        Uri vault = Uri.parse(origin.vault);
                        String path = vault.getPath(), suffix = "/api/public/vault";
                        if ("https".equals(vault.getScheme()) && path != null && path.endsWith(suffix)
                                && film.id.matches("[a-f0-9]{24}")) {
                            updatedUrl = vault.buildUpon().path(path.substring(0, path.length() - suffix.length())
                                    + "/vault/" + film.id + ".m3u8").clearQuery().fragment(null).build().toString();
                        } else {
                            String address = vault.buildUpon().appendQueryParameter("q", film.title)
                                    .appendQueryParameter("limit", "50").build().toString();
                            for (VaultItem row : parseVault(new JSONObject(get(address)))) {
                                if ((!film.id.isEmpty() && film.id.equals(row.id)) || row.releaseKey().equals(film.releaseKey())) {
                                    updatedUrl = row.url; break;
                                }
                            }
                        }
                    }
                } catch (Exception unavailable) {
                    android.util.Log.w("ChannelForgePlayback", "Route refresh failed: " + unavailable.getClass().getSimpleName());
                }
                final Channel replacement = fresh;
                final String movieUrl = updatedUrl;
                runOnUiThread(() -> {
                    video.removeCallbacks(routeDeadline);
                    if (generation != playGeneration || guideVisible || isDestroyed()) return;
                    if (channel != null) {
                        if (replacement != null) {
                            channel.url = replacement.url;
                            channel.continuousUrl = replacement.continuousUrl;
                            channel.fireTvUrl = replacement.fireTvUrl;
                            channel.programs = replacement.programs;
                            channel.guideUrl = replacement.guideUrl;
                            channel.state = replacement.state;
                            channel.airUntil = replacement.airUntil;
                        }
                    } else if (film != null) {
                        if (!movieUrl.isEmpty()) film.url = movieUrl;
                    }
                    resumeAfterRecovery(channel, film);
                });
            });
        }, 750L << (attempt - 1));
    }

    private void failRecovery(String reason) {
        recovering = false;
        playbackFailed = true;
        updatePlaybackScreenAwake();
        showBuffering(phoneLayout ? reason + "." : reason + ". Press OK to retry or Back for the guide.", false);
    }

    private void resumeAfterRecovery(Channel channel, VaultItem film) {
        recovering = false;
        if (channel != null) {
            continueLive.run();
        } else if (film != null) {
            waitForPlayback();
            startStream(film.url, false);
            if (cassetteMotion == null) player.play();
        }
    }

    private Creator studioFor(Channel channel) {
        return studioById(channel.studioId);
    }

    private Creator studioById(String id) {
        for (Creator entry : creators) {
            if (id.equals(entry.id)) return entry;
        }
        return null;
    }

    private void play(int index) {
        if (channels.isEmpty()) return;
        play(channels.get((index + channels.size()) % channels.size()));
    }

    private void play(Channel channel) {
        int index = channels.indexOf(channel);
        if (index >= 0) channelIndex = index;
        beginTune();
        tunedChannel = channel;
        tunedProgramEnd = 0;
        upcomingDue = upcomingShown = false;
        transitionAt = 0;
        streamTitle = tunedChannel.name;
        liveRetries = 0;
        clearPlaybackDeadline();
        activeMovie = null;
        guide.setVisibility(View.GONE);
        guideVisible = false;
        if (touchGuideButton != null) touchGuideButton.setVisibility(View.VISIBLE);
        video.setVisibility(View.VISIBLE);
        video.hideController();
        video.setUseController(false);
        video.setFocusable(true);
        if (liveControlsVisible()) refreshLiveControls();
        else video.requestFocus();
        video.removeCallbacks(continueLive);
        continueLive.run();
        showChannelBanner(tunedChannel, true);
    }

    private void playMovie(VaultItem movie) {
        playMovie(movie, 0);
    }

    private void playMovie(VaultItem movie, long position) {
        hideLiveControls();
        beginTune();
        tunedChannel = null;
        video.removeCallbacks(upcomingProgram);
        video.removeCallbacks(liveProgramBoundary);
        streamTitle = movie.title;
        activeMovie = movie;
        movieFinished = false;
        resumePosition = position;
        movieRetries = 0;
        clearPlaybackDeadline();
        video.removeCallbacks(continueLive);
        guide.setVisibility(View.GONE);
        guideVisible = false;
        video.setVisibility(View.VISIBLE);
        video.setUseController(true);
        video.setFocusable(true);
        video.requestFocus();
        showBuffering("Connecting to the studio…", true);
        waitForPlayback();
        startStream(movie.url, false);
        int generation = playGeneration;
        Runnable startMovie = () -> {
            if (playGeneration == generation && !ejectingTape && activeMovie == movie) player.play();
        };
        animateCassette(true, movie, startMovie);
        // Playback must not depend on the animation reporting that it finished.
        video.postDelayed(() -> {
            if (playGeneration != generation || ejectingTape || activeMovie != movie) return;
            clearCassette();
            if (!player.getPlayWhenReady()) startMovie.run();
        }, 3500);
        showBanner("REWIND CINEMA   •   " + movie.title);
    }
    private String displayNumber(Channel channel, int index) {
        return channel.number.isEmpty() ? String.format(Locale.US, "%03d", index + 1) : channel.number;
    }

    private void showChannelBanner(Channel channel) {
        showChannelBanner(channel, false);
    }

    private void showChannelBanner(Channel channel, boolean userInitiated) {
        if (liveControlsVisible()) {
            refreshLiveControls();
            if (userInitiated) armLiveControlsHide();
            return;
        }
        if (!userInitiated) return;
        if (tvTheme) {
            showLiveControls();
            return;
        }
        String message = "CH " + displayNumber(channel, channelIndex) + "   " + channel.name;
        String[] titles = currentAndNext(channel);
        if (!titles[0].isEmpty()) message += "\nNOW  " + titles[0];
        if (!titles[1].isEmpty()) message += "\nCOMING UP NEXT  " + titles[1];
        if (tvTheme) message += "\nOK  Live controls  ·  Back  Guide";
        showBanner(message, channel.logo);
    }

    private long guideTimeMillis(JSONObject program, String field) {
        long milliseconds = program.optLong(field + "_epoch_ms");
        if (milliseconds > 0) return milliseconds;
        String utc = program.optString(field);
        if (utc.length() < 19) return 0;
        try {
            java.text.SimpleDateFormat format = new java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.US);
            format.setTimeZone(TimeZone.getTimeZone("UTC"));
            return format.parse(utc.substring(0, 19)).getTime();
        } catch (java.text.ParseException error) {
            return 0;
        }
    }

    private void showBuffering(String message, boolean loading) {
        if (loading && tunedChannel != null && Math.abs(System.currentTimeMillis() - transitionAt) < 12000) {
            message = "COMING UP NEXT\n" + transitionTitle;
        }
        bufferLabel.setText(message + (streamTitle.isEmpty() ? "" : "\n" + streamTitle));
        bufferSpinner.setVisibility(loading ? View.VISIBLE : View.GONE);
        if (touchRetry != null) touchRetry.setVisibility(!loading && playbackFailed ? View.VISIBLE : View.GONE);
        if (touchDebugger != null) touchDebugger.setVisibility(!loading && playbackFailed ? View.VISIBLE : View.GONE);
        bufferPanel.setVisibility(View.VISIBLE);
    }

    private void showBanner(String message) { showBanner(message, ""); }

    private void showBanner(String message, String logo) {
        if (liveControlsVisible()) return;
        bannerPanel.removeAllViews();
        if (!logo.isEmpty()) {
            ImageView mark = new ImageView(this);
            mark.setScaleType(ImageView.ScaleType.FIT_CENTER);
            bannerPanel.addView(mark, new LinearLayout.LayoutParams(dp(55), dp(47)));
            posterLoader.execute(() -> loadPoster(logo, mark));
        }
        banner.setText(message);
        bannerPanel.addView(banner, new LinearLayout.LayoutParams(0, -2, 1));
        bannerPanel.setVisibility(View.VISIBLE);
        bannerPanel.removeCallbacks(hideBanner);
        bannerPanel.postDelayed(hideBanner, 5000);
    }

    private final Runnable hideBanner = () -> bannerPanel.setVisibility(View.GONE);

    private void retrySelection() {
        if (!playbackFailed) return;
        if (tunedChannel != null) play(tunedChannel);
        else if (activeMovie != null) {
            movieRetries = 0;
            playbackFailed = false;
            recover("Retrying movie");
        }
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        if (tvTheme && guideVisible && event.getAction() == KeyEvent.ACTION_DOWN
                && event.getKeyCode() == KeyEvent.KEYCODE_DPAD_RIGHT && navigationRail.hasFocus()) {
            for (Map.Entry<Page,TextView> entry : navButtons.entrySet()) if (entry.getValue().isFocused()) {
                openPage(entry.getKey());
                View root = activePage == Page.LIVE ? liveRail : activePage == Page.CINEMA ? movieRail : auxiliaryPage;
                if (root != null) {
                    View remembered = activePage == Page.LIVE && !lastGuideFocusTag.isEmpty() ? root.findViewWithTag(lastGuideFocusTag) : null;
                    if (remembered != null && remembered.isShown()) remembered.requestFocus();
                    else {
                        ArrayList<View> choices = root.getFocusables(View.FOCUS_FORWARD);
                        if (!choices.isEmpty()) choices.get(0).requestFocus();
                    }
                }
                return true;
            }
        }
        int key = event.getKeyCode();
        boolean select = key == KeyEvent.KEYCODE_DPAD_CENTER || key == KeyEvent.KEYCODE_ENTER;
        if (!guideVisible && select && (playbackFailed || consumingRetryKey)) {
            if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0 && playbackFailed) {
                consumingRetryKey = true;
                retrySelection();
            } else if (event.getAction() == KeyEvent.ACTION_UP) consumingRetryKey = false;
            return true;
        }
        if (!guideVisible && activeMovie != null
                && (key == KeyEvent.KEYCODE_BACK || key == KeyEvent.KEYCODE_BUTTON_B)) {
            if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0) ejectMovie();
            return true;
        }
        return super.dispatchKeyEvent(event);
    }

    private JSONObject diagnosticSnapshot() {
        JSONObject result = new JSONObject();
        try {
            result.put("app", BuildConfig.VERSION_NAME).put("engine", "Media3 ExoPlayer").put("trace_id", viewerLease)
                    .put("sdk", Build.VERSION.SDK_INT).put("model", Build.MODEL)
                    .put("directoryLastChecked", directoryChecked).put("directoryCached", directoryStale)
                    .put("studioCount", creators.size()).put("staleGuides", staleGuides.size())
                    .put("firstFrameMs", firstFrameMs).put("bufferMs", player.getTotalBufferedDuration())
                    .put("positionMs", player.getCurrentPosition()).put("playing", player.isPlaying())
                    .put("bandwidthEstimateBps", bandwidth.getBitrateEstimate()).put("retries", totalRetries)
                    .put("temporaryBitrateCapBps", temporaryBitrateCap == Integer.MAX_VALUE ? -1 : temporaryBitrateCap)
                    .put("postStartRebuffers", rebufferCount)
                    .put("postStartRebufferMs", totalRebufferMs + (rebufferStarted == 0 ? 0 : SystemClock.elapsedRealtime() - rebufferStarted))
                    .put("error", lastReason).put("playerErrorCode", lastErrorCode).put("httpError", lastHttpCode)
                    .put("http_resource", lastHttpResource).put("build_revision", BuildConfig.VERSION_CODE)
                    .put("segment_loads", segmentLoads).put("segment_errors", segmentErrors)
                    .put("manifest_errors", manifestErrors).put("slowest_segment_ms", slowestSegmentMs)
                    .put("slowest_manifest_ms", slowestManifestMs)
                    .put("segment_rate_bps", segmentLoadMs == 0 ? -1 : Math.round(8000.0 * segmentLoadBytes / segmentLoadMs))
                    .put("delivery_path", deliveryPath).put("relay_cache_hits", relayCacheHits).put("relay_cache_misses", relayCacheMisses)
                    .put("slowest_relay_upstream_ms", slowestRelayUpstreamMs).put("slowest_studio_response_ms", slowestStudioResponseMs)
                    .put("decoder", decoderName).put("processCpuPercentOfOneCore", cpuPercent)
                    .put("pssKiB", android.os.Debug.getPss()).put("events", new JSONArray(recentEvents));
            if (tunedChannel != null || activeMovie != null) {
                String route = usingPreferredRelay ? "preferred-relay" : skipPreferredRelay ? "registered-fallback" : "registered-route";
                result.put("delivery_route", route);
            }
            Creator source = tunedChannel == null ? currentStudio : studioFor(tunedChannel);
            if (source != null) result.put("studioState", source.state).put("studioLastHeartbeat", source.lastHeartbeat);
            if (tunedChannel != null) {
                String[] upcoming = currentAndNext(tunedChannel);
                result.put("channelState", tunedChannel.state).put("guideHasCurrentProgram", !upcoming[0].isEmpty())
                        .put("guideHasNextProgram", !upcoming[1].isEmpty()).put("currentProgramEndsMs", tunedProgramEnd);
            }
            androidx.media3.common.Format v = player.getVideoFormat(), a = player.getAudioFormat();
            if (v != null) result.put("videoMime", v.sampleMimeType).put("width", v.width)
                    .put("height", v.height).put("videoBitrateBps", v.bitrate);
            if (a != null) result.put("audioMime", a.sampleMimeType).put("audioChannels", a.channelCount);
            androidx.media3.exoplayer.DecoderCounters counters = player.getVideoDecoderCounters();
            if (counters != null) {
                counters.ensureUpdated();
                result.put("renderedFrames", counters.renderedOutputBufferCount).put("droppedFrames", counters.droppedBufferCount);
            }
        } catch (JSONException invalid) { throw new IllegalStateException(invalid); }
        return result;
    }

    private void showDiagnostics() {
        JSONObject snapshot = guideVisible && lastPublicPlayback != null ? lastPublicPlayback : diagnosticSnapshot();
        String report;
        try { report = snapshot.toString(2); } catch (JSONException e) { return; }
        new AlertDialog.Builder(this).setTitle("Playback diagnostics").setMessage(
                (tunedChannel == null ? "" : tunedChannel.name + "\n" + currentAndNext(tunedChannel)[0] + "\n\n") + report)
                .setPositiveButton("Close", null)
                .setNeutralButton("Export report", (dialog, button) -> {
                    pendingReport = report;
                    Intent save = new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/json")
                            .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE, "ChannelForge-playback.json");
                    try { startActivityForResult(save, EXPORT_REPORT); }
                    catch (ActivityNotFoundException unavailable) {
                        pendingReport = null;
                        File folder = getExternalFilesDir(android.os.Environment.DIRECTORY_DOWNLOADS);
                        if (folder == null) { Toast.makeText(this, "Downloads unavailable.", Toast.LENGTH_LONG).show(); return; }
                        File file = new File(folder, "ChannelForge-playback.json");
                        try (FileOutputStream out = new FileOutputStream(file)) {
                            out.write(report.getBytes(StandardCharsets.UTF_8));
                            Toast.makeText(this, "Report saved in " + file, Toast.LENGTH_LONG).show();
                        } catch (IOException e) { Toast.makeText(this, "Report export failed.", Toast.LENGTH_LONG).show(); }
                    }
                }).show();
    }

    @Override public boolean onKeyDown(int key, KeyEvent event) {
        if (key == KeyEvent.KEYCODE_MENU) {
            if (event.getRepeatCount() == 0) {
                if (!guideVisible) choosePlaybackQuality();
                else showDiagnostics();
            }
            return true;
        }
        if (!guideVisible) {
            boolean select = key == KeyEvent.KEYCODE_DPAD_CENTER || key == KeyEvent.KEYCODE_ENTER;
            if (tvTheme && tunedChannel != null && !playbackFailed) {
                if (select) return !liveControlsVisible() || super.onKeyDown(key, event);
                if (liveControlsVisible() && (key == KeyEvent.KEYCODE_BACK || key == KeyEvent.KEYCODE_BUTTON_B
                        || key == KeyEvent.KEYCODE_DPAD_UP || key == KeyEvent.KEYCODE_DPAD_DOWN)) return true;
            }
            if (key == KeyEvent.KEYCODE_BACK || key == KeyEvent.KEYCODE_BUTTON_B || (select && tunedChannel != null)) {
                if (activeMovie != null) ejectMovie();
                else if (tvTheme && tunedChannel != null) openGuideFromLive();
                else {
                    returnToGuide();
                    channelRail.requestFocus();
                }
                return true;
            }
            if (select) {
                video.showController();
                return true;
            }
            if (tunedChannel != null && (key == KeyEvent.KEYCODE_DPAD_UP || key == KeyEvent.KEYCODE_CHANNEL_UP)) {
                play(channelIndex + 1);
                return true;
            }
            if (tunedChannel != null && (key == KeyEvent.KEYCODE_DPAD_DOWN || key == KeyEvent.KEYCODE_CHANNEL_DOWN)) {
                play(channelIndex - 1);
                return true;
            }
        }
        return super.onKeyDown(key, event);
    }

    @Override public boolean onKeyUp(int key, KeyEvent event) {
        if (tvTheme && !guideVisible && tunedChannel != null && !event.isCanceled()) {
            if (liveControlsVisible() && (key == KeyEvent.KEYCODE_BACK || key == KeyEvent.KEYCODE_BUTTON_B)) {
                hideLiveControls();
                return true;
            }
            if (!liveControlsVisible() && !playbackFailed
                    && (key == KeyEvent.KEYCODE_DPAD_CENTER || key == KeyEvent.KEYCODE_ENTER)) {
                showLiveControls();
                return true;
            }
        }
        return super.onKeyUp(key, event);
    }

    private void updatePlaybackScreenAwake() {
        int state = player == null ? Player.STATE_IDLE : player.getPlaybackState();
        boolean requestingVideo = player != null && player.getPlayWhenReady()
                && (state == Player.STATE_BUFFERING || state == Player.STATE_READY);
        boolean keepAwake = resumed && !guideVisible && !ejectingTape && !playbackFailed
                && (recovering || requestingVideo);
        int flag = WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON;
        getWindow().setFlags(keepAwake ? flag : 0, flag);
    }

    @Override protected void onResume() {
        super.onResume();
        resumed = true;
        updatePlaybackScreenAwake();
        if (guide != null) loadDirectory();
        commitUpdate();
        openInstallConfirmation();
    }
    @Override protected void onPause() {
        resumed = false;
        updatePlaybackScreenAwake();
        super.onPause();
    }
    @Override protected void onStop() {
        if (isFinishing()) {
            JSONObject metrics = guideVisible && lastPublicPlayback != null ? lastPublicPlayback : diagnosticSnapshot();
            new AlphaDiagnostics(this).submit(metrics, null);
        }
        returnToGuide();
        super.onStop();
    }

    private boolean motionEnabled() {
        return Settings.Global.getFloat(getContentResolver(), Settings.Global.ANIMATOR_DURATION_SCALE, 1f) != 0f;
    }

    private void focusHomeNavigation() {
        TextView home = navButtons.get(Page.HOME);
        if (home != null && guideVisible && activePage == Page.HOME) home.requestFocusFromTouch();
    }

    @Override public void onBackPressed() {
        if (!guideVisible && activeMovie != null) ejectMovie();
        else if (liveControlsVisible()) hideLiveControls();
        else if (!guideVisible && tvTheme && tunedChannel != null) openGuideFromLive();
        else if (!guideVisible) returnToGuide();
        else if (phonePortrait && !menuCollapsed) setMenuCollapsed(true);
        else if (activePage != Page.HOME) {
            openPage(Page.HOME);
            if (!phoneLayout) focusHomeNavigation();
        }
        else super.onBackPressed();
    }

    private void clearCassette() {
        revealMovie = null;
        View previous = cassetteMotion;
        cassetteMotion = null;
        if (cassetteAnimator != null) { cassetteAnimator.cancel(); cassetteAnimator = null; }
        if (previous != null) activityRoot.removeView(previous);
    }

    private void animateCassette(boolean inserting, VaultItem movie, Runnable complete) {
        clearCassette();
        if (!motionEnabled()) { complete.run(); return; }
        FrameLayout layer = new FrameLayout(this);
        layer.setBackground(surface(new int[]{color("#090914"), color("#3E2153"), color("#100D22")}, 0, 0, 0));
        int width = Math.min(dp(390), activityRoot.getWidth() * 3 / 4);
        int glassHeight = Math.min(dp(150), activityRoot.getHeight() / 3);
        FrameLayout cabinet = new FrameLayout(this);
        cabinet.setBackground(surface(new int[]{color("#675E70"), color("#302C3A"), color("#17151D")}, color("#87788D"), 2, 14));
        FrameLayout.LayoutParams body = new FrameLayout.LayoutParams(width, glassHeight + dp(60), Gravity.CENTER);
        layer.addView(cabinet, body);
        cabinet.setTranslationY(-glassHeight / 2f);
        TextView glass = text("", 12, true);
        glass.setGravity(Gravity.CENTER);
        glass.setBackground(surface(new int[]{color("#303B49"), color("#101A22"), color("#0A1016")}, color("#151521"), 3, 16));
        FrameLayout.LayoutParams bezel = new FrameLayout.LayoutParams(-1, glassHeight, Gravity.TOP);
        bezel.setMargins(dp(13), dp(7), dp(24), 0);
        cabinet.addView(glass, bezel);
        TextView slot = text("", 13, true);
        slot.setBackground(surface(new int[]{color("#08060C"), color("#211F33")}, color("#9F76AA"), 2, 6));
        layer.addView(slot, new FrameLayout.LayoutParams(width * 4 / 5, dp(33), Gravity.CENTER));
        CassetteView tape = new CassetteView(this, movie.title);
        tape.setPosition(inserting ? 0 : 1);
        Bitmap poster = posters.get(movie.poster);
        if (poster != null) tape.setPoster(poster);
        else if (!movie.poster.isEmpty()) posterLoader.execute(() -> {
            Bitmap loaded = moviePoster(movie);
            if (loaded != null) runOnUiThread(() -> {
                if (cassetteMotion == layer) tape.setPoster(loaded);
            });
        });
        layer.addView(tape, new FrameLayout.LayoutParams(-1, -1));
        activityRoot.addView(layer, new FrameLayout.LayoutParams(-1, -1));
        cassetteMotion = layer;
        cassetteAnimator = ValueAnimator.ofFloat(inserting ? 0 : 1, inserting ? 1 : 0);
        cassetteAnimator.setDuration(inserting ? 1800 : 850);
        cassetteAnimator.addUpdateListener(animation -> tape.setPosition((float) animation.getAnimatedValue()));
        cassetteAnimator.addListener(new AnimatorListenerAdapter() {
            @Override public void onAnimationEnd(Animator animation) {
                if (cassetteMotion != layer) return;
                cassetteAnimator = null;
                if (!inserting) { clearCassette(); complete.run(); return; }
                tape.setVisibility(View.GONE);
                glass.setText("Buffering movie…");
                revealMovie = () -> {
                    revealMovie = null;
                    glass.setText("");
                    glass.setBackground(surface(new int[]{color("#C2E6DF"), color("#467277")}, color("#171521"), 3, 16));
                    glass.setScaleY(.025f);
                    glass.animate().scaleY(1f).alpha(.7f).setDuration(420).withEndAction(() -> {
                        if (cassetteMotion != layer) return;
                        clearCassette();
                        complete.run();
                    }).start();
                };
                if (player.getPlaybackState() == Player.STATE_READY) revealMovie.run();
            }
        });
        cassetteAnimator.start();
    }

    private void ejectMovie() {
        if (ejectingTape || activeMovie == null) return;
        rememberMovie();
        ejectingTape = true;
        ++playGeneration;
        clearPlaybackDeadline();
        video.hideController();
        player.pause();
        animateCassette(false, activeMovie, () -> {
            returnToGuide();
            if (insertMovie != null) insertMovie.post(() -> {
                if (guideVisible && insertMovie != null) insertMovie.requestFocusFromTouch();
            });
        });
    }

    private void returnToGuide() {
        releaseLiveViewer();
        boolean refreshAfterStall = !guideVisible && resumed
                && (playbackFailed || playbackWaiting || liveRetries > 0 || movieRetries > 0);
        if (tunedChannel != null || activeMovie != null) {
            lastPublicPlayback = diagnosticSnapshot();
        }
        ++playGeneration;
        recovering = false;
        finishRebuffer();
        video.removeCallbacks(watchdog);
        video.removeCallbacks(resetPlaybackRetries);
        ejectingTape = false;
        consumingRetryKey = false;
        clearCassette();
        tunedChannel = null;
        rememberMovie();
        activeMovie = null;
        playbackFailed = false;
        clearPlaybackDeadline();
        video.hideController();
        video.removeCallbacks(continueLive);
        video.removeCallbacks(upcomingProgram);
        video.removeCallbacks(liveProgramBoundary);
        player.stop();
        player.clearMediaItems();
        video.setFocusable(false);
        video.setVisibility(View.GONE);
        guideVisible = true;
        updatePlaybackScreenAwake();
        hideLiveControls();
        guide.setVisibility(View.VISIBLE);
        if (touchGuideButton != null) touchGuideButton.setVisibility(View.GONE);
        bannerPanel.setVisibility(View.GONE);
        bufferPanel.setVisibility(View.GONE);
        streamTitle = "";
        if (activePage == Page.LIVE) showLoadedChannels();
        if (activePage == Page.CONTINUE) syncStudioScreen();
        if (refreshAfterStall) loadDirectory();
    }
    private void releaseLiveViewer() {
        String address = liveDepartureUrl;
        liveDepartureUrl = "";
        if (!address.isEmpty() && !departureLoader.isShutdown()) departureLoader.execute(() -> {
            try { get(address); } catch (Exception ignored) { /* A lost connection times out at Studio. */ }
        });
    }

    @Override protected void onDestroy() {
        releaseLiveViewer();
        departureLoader.shutdown();
        if (menuSounds != null) {
            menuSounds.release();
            menuSoundReady = false;
        }
        unregisterReceiver(updateResult);
        updateLoader.shutdownNow();
        if (updateSession >= 0 && !installerOpened) abandonUpdate(updateSession);
        if (guide != null) {
            guide.removeCallbacks(directoryRefresh);
            guide.removeCallbacks(directoryRetry);
        }
        posterLoader.shutdownNow();
        movieCatalogLoader.shutdownNow();
        movieCoverLoader.shutdownNow();
        homeCatalogLoader.shutdownNow();
        studioLoader.shutdownNow();
        recoveryLoader.shutdownNow();
        clearPlaybackDeadline();
        video.setPlayer(null);
        player.release();
        super.onDestroy();
    }

    private static double channelNumberValue(String value) {
        try { return Double.parseDouble(value); } catch (NumberFormatException ignored) { return Double.MAX_VALUE; }
    }

    private static class Creator {
        final String name, description, playlist, vault, channelStatus;
        final boolean cinemaSupported;
        String id, state = "broadcasting";
        String playbackOrigin = "";
        long lastHeartbeat;
        long updatedAt;
        final Map<String,String> channelNumbers = new HashMap<>();
        Creator(String name, String description, String playlist, String vault, String channelStatus, boolean cinemaSupported) {
            this.name = name;
            this.description = description;
            this.playlist = playlist;
            this.id = playlist;
            this.vault = vault;
            this.channelStatus = channelStatus;
            this.cinemaSupported = cinemaSupported;
        }
    }
    private static class Channel {
        final String name;
        String url, id = "", studioId = "", state = "broadcasting";
        String number = "", logo = "", guideUrl = "", studio = "", continuousUrl = "", fireTvUrl = "";
        String rating = "";
        int ratingRank = 10;
        boolean automaticNumber;
        long homeScore;
        long airUntil;
        JSONArray programs;
        Channel(String name, String url) { this.name = name; this.url = url; }

        String liveUrl(int retries, boolean phone) {
            if (retries >= 2) {
                if (retries == 2 && !fireTvUrl.isEmpty() && !continuousUrl.isEmpty()
                        && !fireTvUrl.equals(continuousUrl)) return continuousUrl;
                if (!url.isEmpty()) return url;
            }
            if (phone && !continuousUrl.isEmpty() && (retries == 0 || fireTvUrl.isEmpty())) return continuousUrl;
            if (!fireTvUrl.isEmpty()) return fireTvUrl;
            return continuousUrl.isEmpty() ? url : continuousUrl;
        }
    }
    private static class VaultItem {
        final String title, year, summary, poster, fullPoster;
        long addedAt, homeScore;
        String url, id = "", studioId = "", backdrop = "";
        VaultItem(String title, String year, String summary, String poster, String fullPoster, String url) {
            this.title = title;
            this.year = year;
            this.summary = summary;
            this.poster = poster;
            this.fullPoster = fullPoster;
            this.url = url;
        }
        String releaseKey() {
            String name = Normalizer.normalize(title, Normalizer.Form.NFKC).toLowerCase(Locale.ROOT)
                    .replaceAll("[^\\p{L}\\p{N}_]+", " ").trim();
            return name.isEmpty() ? url : name + "\n" + year.trim();
        }
    }
}
