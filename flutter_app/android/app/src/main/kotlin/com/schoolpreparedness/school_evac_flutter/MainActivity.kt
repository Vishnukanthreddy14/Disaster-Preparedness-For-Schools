package com.schoolpreparedness.school_evac_flutter

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.location.GnssMeasurementsEvent
import android.location.LocationListener
import android.location.LocationManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.io.FileWriter

class MainActivity : FlutterActivity() {
    private val methodChannelName = "com.schoolpreparedness.evac/gnss"
    private val eventChannelName = "com.schoolpreparedness.evac/gnss_stream"

    private var eventSink: EventChannel.EventSink? = null
    private var writer: FileWriter? = null
    private var activeFile: File? = null
    private var rawCount = 0
    private var taggedCount = 0
    private var visibleSats = 0
    private var l5Count = 0
    private var lastLat: Double? = null
    private var lastLon: Double? = null
    private var lastAlt: Double? = null
    private var isLogging = false

    private val locationManager by lazy {
        getSystemService(Context.LOCATION_SERVICE) as LocationManager
    }

    private val measCallback = object : GnssMeasurementsEvent.Callback() {
        override fun onGnssMeasurementsReceived(event: GnssMeasurementsEvent) {
            val fw = writer ?: return
            val clock = event.clock
            val utcMs = System.currentTimeMillis()
            val fullBias = if (clock.hasFullBiasNanos()) clock.fullBiasNanos else 0L
            val bias = if (clock.hasBiasNanos()) clock.biasNanos else 0.0
            val leapSec = if (clock.hasLeapSecond()) clock.leapSecond.toString() else "18"
            l5Count = event.measurements.count {
                it.hasCarrierFrequencyHz() && kotlin.math.abs(it.carrierFrequencyHz - 1176.45e6) < 25e6
            }
            visibleSats = event.measurements.size

            synchronized(this@MainActivity) {
                for (m in event.measurements) {
                    val freq = if (m.hasCarrierFrequencyHz()) m.carrierFrequencyHz.toString() else "1575420000.0"
                    val line = buildString {
                        append("Raw,").append(utcMs).append(",")
                        append(clock.timeNanos).append(",").append(leapSec).append(",")
                        append(if (clock.hasTimeUncertaintyNanos()) clock.timeUncertaintyNanos else "").append(",")
                        append(fullBias).append(",").append(bias).append(",")
                        append(if (clock.hasBiasUncertaintyNanos()) clock.biasUncertaintyNanos else "").append(",")
                        append(if (clock.hasDriftNanosPerSecond()) clock.driftNanosPerSecond else "").append(",")
                        append(if (clock.hasDriftUncertaintyNanosPerSecond()) clock.driftUncertaintyNanosPerSecond else "").append(",")
                        append(clock.hardwareClockDiscontinuityCount).append(",")
                        append(m.svid).append(",")
                        append(m.timeOffsetNanos).append(",")
                        append(m.state).append(",")
                        append(m.receivedSvTimeNanos).append(",")
                        append(m.receivedSvTimeUncertaintyNanos).append(",")
                        append(m.cn0DbHz).append(",")
                        append(m.pseudorangeRateMetersPerSecond).append(",")
                        append(m.pseudorangeRateUncertaintyMetersPerSecond).append(",")
                        append(m.accumulatedDeltaRangeState).append(",")
                        append(m.accumulatedDeltaRangeMeters).append(",")
                        append(m.accumulatedDeltaRangeUncertaintyMeters).append(",")
                        append(freq).append(",,,,,,")
                        append(m.constellationType).append(",,")
                        append(if (Build.VERSION.SDK_INT >= 30 && m.hasBasebandCn0DbHz()) m.basebandCn0DbHz else "")
                    }
                    fw.appendLine(line)
                }
                fw.flush()
                rawCount += event.measurements.size
                emitStatus()
            }
        }
    }

    private val locationListener = LocationListener { loc ->
        lastLat = loc.latitude
        lastLon = loc.longitude
        lastAlt = loc.altitude
        emitStatus()
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        EventChannel(flutterEngine.dartExecutor.binaryMessenger, eventChannelName)
            .setStreamHandler(object : EventChannel.StreamHandler {
                override fun onListen(arguments: Any?, events: EventChannel.EventSink?) {
                    eventSink = events
                    emitStatus()
                }
                override fun onCancel(arguments: Any?) {
                    eventSink = null
                }
            })

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, methodChannelName)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "startLogging" -> {
                        if (ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION)
                            != PackageManager.PERMISSION_GRANTED
                        ) {
                            ActivityCompat.requestPermissions(
                                this,
                                arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION),
                                101,
                            )
                            result.error("PERMISSION", "Location permission requested; retry after granting.", null)
                        } else {
                            result.success(startRawLogging().absolutePath)
                        }
                    }
                    "tagWaypoint" -> {
                        val role = call.argument<String>("role") ?: "perimeter"
                        val label = call.argument<String>("label") ?: "Waypoint"
                        tagWaypoint(role, label)
                        result.success(null)
                    }
                    "stopLogging" -> {
                        result.success(stopRawLogging()?.absolutePath)
                    }
                    else -> result.notImplemented()
                }
            }
    }

    @SuppressLint("MissingPermission")
    private fun startRawLogging(): File {
        val outDir = File(filesDir, "gnss_walks").apply { mkdirs() }
        val file = File(outDir, "gnss_log_flutter_${System.currentTimeMillis()}.txt")
        val fw = FileWriter(file, false)
        fw.appendLine("# Version: v1.0.0 FlutterAndroid Model: ${Build.MODEL}")
        fw.appendLine(
            "# Raw,utcTimeMillis,TimeNanos,LeapSecond,TimeUncertaintyNanos," +
                "FullBiasNanos,BiasNanos,BiasUncertaintyNanos,DriftNanosPerSecond," +
                "DriftUncertaintyNanosPerSecond,HardwareClockDiscontinuityCount," +
                "Svid,TimeOffsetNanos,State,ReceivedSvTimeNanos,ReceivedSvTimeUncertaintyNanos," +
                "Cn0DbHz,PseudorangeRateMetersPerSecond,PseudorangeRateUncertaintyMetersPerSecond," +
                "AccumulatedDeltaRangeState,AccumulatedDeltaRangeMeters,AccumulatedDeltaRangeUncertaintyMeters," +
                "CarrierFrequencyHz,CarrierCycles,CarrierPhase,CarrierPhaseUncertainty," +
                "MultipathIndicator,SnrInDb,ConstellationType,AgcDb,BasebandCn0DbHz"
        )
        fw.appendLine("# Fix,Provider,LatitudeDegrees,LongitudeDegrees,AltitudeMeters,SpeedMps,AccuracyMeters,BearingDegrees,UnixTimeMillis,PointId,Role,Label")
        fw.flush()

        writer = fw
        activeFile = file
        rawCount = 0
        taggedCount = 0
        isLogging = true

        locationManager.registerGnssMeasurementsCallback(measCallback, Handler(Looper.getMainLooper()))
        locationManager.requestLocationUpdates(
            LocationManager.GPS_PROVIDER, 1000L, 0f, locationListener, Looper.getMainLooper()
        )
        emitStatus()
        return file
    }

    private fun tagWaypoint(role: String, label: String) {
        val fw = writer ?: return
        val lat = lastLat ?: return
        val lon = lastLon ?: return
        val alt = lastAlt ?: 0.0
        taggedCount += 1
        val pid = "${role}_$taggedCount"
        synchronized(this) {
            fw.appendLine("Fix,GPS,$lat,$lon,$alt,0.0,3.0,0.0,${System.currentTimeMillis()},$pid,$role,$label")
            fw.flush()
        }
        emitStatus()
    }

    private fun stopRawLogging(): File? {
        try {
            locationManager.unregisterGnssMeasurementsCallback(measCallback)
            locationManager.removeUpdates(locationListener)
            writer?.flush()
            writer?.close()
        } catch (_: Exception) {
        }
        writer = null
        isLogging = false
        emitStatus()
        return activeFile
    }

    private fun emitStatus() {
        Handler(Looper.getMainLooper()).post {
            eventSink?.success(
                mapOf(
                    "isLogging" to isLogging,
                    "rawCount" to rawCount,
                    "taggedCount" to taggedCount,
                    "visibleSats" to visibleSats,
                    "l5Count" to l5Count,
                    "lat" to lastLat,
                    "lon" to lastLon,
                    "alt" to lastAlt,
                    "filePath" to activeFile?.absolutePath,
                )
            )
        }
    }
}
