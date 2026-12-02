//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU Lesser General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
// 
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU Lesser General Public License for more details.
// 
// You should have received a copy of the GNU Lesser General Public License
// along with this program.  If not, see http://www.gnu.org/licenses/.
// 

#include "StreamingSink.h"
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <sstream>
#include <vector>

namespace ecsnetpp {

Define_Module(StreamingSink);

void StreamingSink::initialize() {
    e2eP99Signal = registerSignal("e2eP99");
    omnetpp::cModule* submodule = getParentModule()->getSubmodule("cpuCoreScheduler");
    myCpuCoreScheduler = check_and_cast<ICpuCoreScheduler *>(submodule);
    ackersEnabled = getAncestorPar("ackersEnabled").boolValue();
    perCoreFreq = getAncestorPar("perCoreFreq").doubleValue();
    // Prefer the sink's own slaLatency (per-sink SLA within one cloud node). When unset
    // (-1s sentinel) fall back to the nearest ANCESTOR declaring slaLatency (e.g. the parent
    // CloudNodeA) — legacy per-cloud-node behaviour. We walk parents explicitly instead of
    // getAncestorPar() because, now that the sink itself declares slaLatency, getAncestorPar
    // resolves to the sink's own parameter rather than the cloud node's.
    double ownSla = par("slaLatency").doubleValue();
    if (ownSla > 0) {
        slaLatency = ownSla;
    } else {
        slaLatency = 0.1; // safe default if no ancestor declares it
        for (cModule* anc = getParentModule(); anc != nullptr; anc = anc->getParentModule()) {
            if (anc->hasPar("slaLatency")) {
                double ancSla = anc->par("slaLatency").doubleValue();
                if (ancSla > 0) slaLatency = ancSla;
                break;
            }
        }
    }
//    if (isProcessingDelayInCpuCycles) {
//        cyclesPerEvent = par("cyclesPerEvent").doubleValue();
//    } else {
        processingDelayPerEvent = par("processingDelayPerEvent").doubleValue();
//    }
    mySenders = par("mySenders").stringValue();
    mySTaskCategory = par("mySTaskCategory").stringValue();
    lastCPUIndex = 0;
    cpuCores = getAncestorPar("cores").longValue();
    if (cpuCores < 1) {
        throw new cRuntimeError("Number of CPU Cores is not set.");
    }

    // Read costPerGB from the cloud node's outgoing Ethernet channel
    cGate* ethOut = getParentModule()->gate("ethg$o", 0);
    cChannel* chan = ethOut ? ethOut->getChannel() : nullptr;
    if (chan && chan->hasPar("costPerGB")) {
        costPerGB = chan->par("costPerGB").doubleValue();
    }
    EV << getFullPath() << ": link costPerGB = " << costPerGB << " USD/GB" << endl;

    WINDOW_INTERVAL_S = par("reportWindowInterval").doubleValue();
    windowTimerMsg = new cMessage("windowTimer");
    scheduleAt(simTime() + WINDOW_INTERVAL_S, windowTimerMsg);
}

void StreamingSink::handleMessage(cMessage *msg) {
    if (msg->isSelfMessage()) {
        simtime_t windowStart = simTime() - WINDOW_INTERVAL_S;

        // --- per-hop bottleneck thresholds ---
        // NETWORK_THRESHOLD_FACTOR: linkMean > fraction of the hop's SLA fair share.
        // COMPUTE_THRESHOLD_FACTOR: procMean > fraction of the same fair share.
        //   Set lower than the network factor because the CPU model produces
        //   tighter-bounded contention scaling (FCFS M/G/1) — compute saturation
        //   shows up at lower absolute ms than link congestion.
        // COMPUTE_QUEUE_THRESHOLD: fallback signal for compute (CPU queue depth).
        static constexpr double NETWORK_THRESHOLD_FACTOR  = 0.5;
        static constexpr double COMPUTE_THRESHOLD_FACTOR  = 0.3;
        static constexpr int    COMPUTE_QUEUE_THRESHOLD   = 2;

        int totalEvents = 0;
        for (auto& kv : pathStats) totalEvents += (int)kv.second.e2eLatencies.size();

        if (totalEvents > 0) {
            // Helper: split "taskName@deviceName" into {"taskName", "deviceName"}
            auto splitLabel = [](const std::string& label, std::string& op, std::string& dev) {
                auto p = label.find('@');
                if (p != std::string::npos) {
                    op  = label.substr(0, p);
                    dev = label.substr(p + 1);
                } else {
                    op  = label;
                    dev = "?";
                }
            };

            // Helper: JSON-escape a string (handle quotes and backslashes)
            auto jsonStr = [](const std::string& s) -> std::string {
                std::string out = "\"";
                for (char c : s) {
                    if      (c == '"')  out += "\\\"";
                    else if (c == '\\') out += "\\\\";
                    else                out += c;
                }
                out += "\"";
                return out;
            };

            std::ostringstream oss;
            oss << std::fixed << std::setprecision(3);

            // Accumulator for observed link delay per device this window.
            // key = device short name (e.g. "transitNodes[0]"), value = (sum_ms, count)
            std::map<std::string, std::pair<double,int>> devLinkAccum;

            // Track which paths had events in THIS window so the aggregation
            // below only considers them. Without this, paths whose routing
            // changed (e.g. after RE_ROUTE or SPLIT_LOAD) retain a stale
            // prevP99 from their last active window — and that stale value
            // dominates max(prevP99), making the window_summary p99 look
            // frozen at the breach peak even after the system has recovered.
            std::vector<PathWindowStats*> activePathsThisWindow;
            int windowSlaViolations = 0;

            // Build paths array
            std::ostringstream pathsArr;
            pathsArr << std::fixed << std::setprecision(3);
            bool firstPath = true;
            for (auto& kv : pathStats) {
                const std::string& pathKey = kv.first;
                PathWindowStats& ps = kv.second;
                int n = (int)ps.e2eLatencies.size();
                if (n == 0) continue;
                activePathsThisWindow.push_back(&ps);

                std::vector<double> sortedE2e = ps.e2eLatencies;
                std::sort(sortedE2e.begin(), sortedE2e.end());
                double e2eP99 = sortedE2e[(int)std::ceil(0.99 * n) - 1];
                double e2eSum = 0;
                for (double v : ps.e2eLatencies) e2eSum += v;

                const char* trend = "STABLE";
                if (ps.prevP99 >= 0) {
                    if      (e2eP99 > ps.prevP99 * 1.05) trend = "RISING";
                    else if (e2eP99 < ps.prevP99 * 0.95) trend = "FALLING";
                }
                ps.prevP99 = e2eP99;

                double budgetPct = (slaLatency > 0) ? (e2eP99 / slaLatency * 100.0) : 0.0;
                const char* trigger;
                if      (e2eP99 > slaLatency) trigger = "BREACH";
                else if (budgetPct >= 90.0)   trigger = "WARN";
                else                          trigger = "OK";

                if (!firstPath) pathsArr << ",";
                firstPath = false;

                pathsArr << "{";
                pathsArr << "\"path_key\":" << jsonStr(pathKey) << ",";
                pathsArr << "\"events\":"          << n                    << ",";
                pathsArr << "\"p99_current_s\":"   << e2eP99               << ",";
                pathsArr << "\"e2e_mean_s\":"       << (e2eSum / n)         << ",";
                pathsArr << "\"p99_trend\":"        << jsonStr(trend)       << ",";
                pathsArr << std::setprecision(1);
                pathsArr << "\"budget_used_pct\":"  << budgetPct            << ",";
                pathsArr << "\"trigger_reason\":"   << jsonStr(trigger)     << ",";
                pathsArr << std::setprecision(3);

                // Build hops array
                pathsArr << "\"hops\":[";
                bool firstHop = true;
                double cumulativeMs = 0.0;
                for (int h = 0; h < ps.maxHops && h < MAX_HOPS; h++) {
                    int cnt = ps.hopCount[h];
                    if (cnt == 0) continue;
                    double linkMean  = ps.hopLinkSum[h]  / cnt;
                    double procMean  = ps.hopProcSum[h]  / cnt;
                    int    queueMean = (int)(ps.hopQueueSum[h] / cnt);
                    cumulativeMs    += linkMean + procMean;

                    std::string toOp, toDev;
                    splitLabel(ps.hopLabels[h].empty() ? "?" : ps.hopLabels[h], toOp, toDev);

                    // Accumulate observed link delay for this device
                    devLinkAccum[toDev].first  += linkMean;
                    devLinkAccum[toDev].second += 1;

                    double fairShareMs = (slaLatency * 1000.0) / ps.maxHops;
                    double netBudgetMs  = fairShareMs * NETWORK_THRESHOLD_FACTOR;
                    double procBudgetMs = fairShareMs * COMPUTE_THRESHOLD_FACTOR;
                    bool networkBad = linkMean  > netBudgetMs;
                    // Use procMean as the primary compute signal — it already
                    // includes CPU-side queueing wait (CPUCore stamps procMs as
                    // simTime() - operatorIngressTime when processing completes,
                    // which scales with queue depth at insertion).
                    bool computeBad = procMean > procBudgetMs
                                   || queueMean >= COMPUTE_QUEUE_THRESHOLD;
                    const char* bottleneck;
                    if (networkBad && computeBad) {
                        // Tie-break: report whichever contribution dominates
                        // (more than 20% larger than the other). If they're
                        // similar, report BOTH so the optimizer knows both
                        // signals are elevated.
                        if      (procMean > linkMean * 1.2) bottleneck = "COMPUTE";
                        else if (linkMean > procMean * 1.2) bottleneck = "NETWORK";
                        else                                 bottleneck = "BOTH";
                    } else if (networkBad) bottleneck = "NETWORK";
                    else if   (computeBad) bottleneck = "COMPUTE";
                    else                   bottleneck = "OK";

                    if (!firstHop) pathsArr << ",";
                    firstHop = false;

                    pathsArr << "{";
                    pathsArr << "\"hop\":"           << h                      << ",";
                    pathsArr << "\"to_op\":"         << jsonStr(toOp)          << ",";
                    pathsArr << "\"to_device\":"     << jsonStr(toDev)         << ",";
                    pathsArr << "\"link_ms\":"       << linkMean               << ",";
                    pathsArr << "\"processing_ms\":" << procMean               << ",";
                    pathsArr << "\"cumulative_ms\":" << cumulativeMs           << ",";
                    pathsArr << "\"queue_depth\":"   << queueMean              << ",";
                    pathsArr << "\"bottleneck\":"    << jsonStr(bottleneck);
                    pathsArr << "}";
                }
                pathsArr << "]}";  // close hops array and path object

                // count SLA violations before clearing
                for (double e2e : ps.e2eLatencies)
                    if (e2e > slaLatency) windowSlaViolations++;

                // reset per-path window data (preserve prevP99)
                ps.e2eLatencies.clear();
                ps.networkLatencies.clear();
                std::fill(ps.hopLinkSum,  ps.hopLinkSum  + MAX_HOPS, 0.0);
                std::fill(ps.hopProcSum,  ps.hopProcSum  + MAX_HOPS, 0.0);
                std::fill(ps.hopQueueSum, ps.hopQueueSum + MAX_HOPS, 0.0);
                std::fill(ps.hopCount,    ps.hopCount    + MAX_HOPS, 0);
                ps.maxHops = 0;
            }

            // Update persistent observed link delay map from this window's data
            for (auto& kv : devLinkAccum)
                latestLinkDelayPerDevice[kv.first] = kv.second.first / kv.second.second;

            // Assemble top-level TRIGGER_REPORT object — one line of JSON
            oss << "{";
            oss << "\"type\":\"TRIGGER_REPORT\",";
            oss << "\"window_start_s\":" << windowStart.dbl() << ",";
            oss << "\"window_end_s\":"   << simTime().dbl()   << ",";
            oss << "\"sink\":"           << jsonStr(mySTaskCategory)                    << ",";
            oss << "\"node\":"           << jsonStr(getParentModule()->getFullPath())   << ",";
            oss << "\"l_target_s\":"     << slaLatency                                 << ",";
            oss << "\"paths\":["         << pathsArr.str() << "]";
            oss << "}";

            if (reportEmitter) reportEmitter(oss.str());
            else std::cout << oss.str() << "\n";

            // Notify ECSBuilder with structured data for WINDOW_SUMMARY.
            if (windowSummaryCallback) {
                WindowSummaryData wd;
                wd.sinkName = mySTaskCategory;
                wd.events   = totalEvents;
                // worst P99 across paths that had events THIS window only.
                // Using the full pathStats map would surface stale prevP99
                // values from paths that became dormant after routing changes.
                for (auto* ps : activePathsThisWindow) {
                    if (ps->prevP99 > wd.p99_s) wd.p99_s = ps->prevP99;
                }
                wd.budgetPct = (slaLatency > 0) ? (wd.p99_s / slaLatency * 100.0) : 0.0;
                if      (wd.p99_s > slaLatency) wd.status = "BREACH";
                else if (wd.budgetPct >= 90.0)  wd.status = "WARN";
                wd.slaViolations = windowSlaViolations;
                // Collect all operator categories seen on any path to this sink.
                // Path key format: "src@dev:op1@dev:op2@dev:..." — skip index 0 (source);
                // strip "@device" suffix from each hop to get the bare category name.
                for (auto& kv : pathStats) {
                    std::string remaining = kv.first;
                    bool first = true;
                    size_t pos = 0;
                    while ((pos = remaining.find(':')) != std::string::npos) {
                        std::string tok = remaining.substr(0, pos);
                        remaining = remaining.substr(pos + 1);
                        if (!first) {
                            size_t at = tok.find('@');
                            wd.upstreamOperators.insert(at != std::string::npos ? tok.substr(0, at) : tok);
                        }
                        first = false;
                    }
                    if (!first && !remaining.empty()) {
                        size_t at = remaining.find('@');
                        wd.upstreamOperators.insert(at != std::string::npos ? remaining.substr(0, at) : remaining);
                    }
                }
                windowSummaryCallback(wd, simTime().dbl(), windowStart.dbl());
            }
        } else {
            // Emit a minimal JSON heartbeat for zero-event windows
            std::ostringstream hb;
            hb << "{\"type\":\"TRIGGER_REPORT\""
               << ",\"window_start_s\":" << windowStart.dbl()
               << ",\"window_end_s\":"   << simTime().dbl()
               << ",\"sink\":\""         << mySTaskCategory << "\""
               << ",\"node\":\""         << getParentModule()->getFullPath() << "\""
               << ",\"l_target_s\":"     << slaLatency
               << ",\"paths\":[]}";
            if (reportEmitter) reportEmitter(hb.str());
            else std::cout << hb.str() << "\n";

            // Zero-event window: still notify so the window count stays in sync.
            if (windowSummaryCallback) {
                WindowSummaryData wd;
                wd.sinkName = mySTaskCategory;  // events=0, p99=0, status="OK" — defaults
                windowSummaryCallback(wd, simTime().dbl(), windowStart.dbl());
            }
        }

        scheduleAt(simTime() + WINDOW_INTERVAL_S, windowTimerMsg);
        return;
    }

    if (msg->arrivedOn("fromCPU")) {
        StreamingMessage *pk = check_and_cast<StreamingMessage *>(msg);

        // Build path key from sourceLabel + hop node labels
        std::string pathKey = pk->getSourceLabel();
        int numHops = pk->getNumHops();
        for (int h = 0; h < numHops && h < MAX_HOPS; h++) {
            pathKey += ":";
            pathKey += pk->getHopNodeLabel(h);
        }

        double _networkDelay = pk->getNetworkDelay();
        double _processingDelay = pk->getProcessingDelay();
        emit(transmissionTimeSignal, _networkDelay);
        emit(processingTimeSignal, _processingDelay);
        emit(latencySignal, _networkDelay + _processingDelay);
        double e2e = (simTime() - pk->getCreationTime()).dbl();
        // Filter warmup-period events from the whole-run e2eLatencies vector
        // used by finish() to compute the run's reported P99. Per-path window
        // stats below are unfiltered: the first sub-warmup window will show
        // an inflated BREACH which the plotter / parser is expected to drop.
        if (simTime() >= getSimulation()->getWarmupPeriod())
            e2eLatencies.push_back(e2e);

        // Accumulate into per-path stats
        PathWindowStats& ps = pathStats[pathKey];
        ps.e2eLatencies.push_back(e2e);
        ps.networkLatencies.push_back(_networkDelay);
        ps.sourceLabel = pk->getSourceLabel();
        for (int h = 0; h < numHops && h < MAX_HOPS; h++) {
            ps.hopLinkSum[h]  += pk->getHopLinkMs(h);
            ps.hopProcSum[h]  += pk->getHopProcMs(h);
            ps.hopQueueSum[h] += pk->getHopQueueDepth(h);
            ps.hopCount[h]++;
            ps.hopLabels[h] = pk->getHopNodeLabel(h);
        }
        if (numHops > ps.maxHops) ps.maxHops = numHops;

        emit(edgeProcessingTimeSignal, pk->getEdgeProcessingDelay());
        emit(receivedStreamingMsgsSignal, pk);
        totalBytesReceived += pk->getByteLength();

        delete msg;
    } else if (msg->arrivedOn("incomingStream")) {
        StreamingMessage *msgToSend = check_and_cast<StreamingMessage *>(msg);

        // Local delivery (no TCP supervisor): stamp 0ms link delay so CPUCore records si as a hop
        if (!msgToSend->getPendingHopStamp()) {
            int hop = msgToSend->getNumHops();
            if (hop >= 0 && hop < 8) {
                msgToSend->setHopLinkMs(hop, 0.0);
                msgToSend->setPendingHopStamp(true);
            }
        }

        msgToSend->setSender(mySTaskCategory);
        msgToSend->setIsProcessingDelayInCyclesPerEvent(isProcessingDelayInCpuCycles);
        msgToSend->setProcessingDelayPerEvent(processingDelayPerEvent);
        msgToSend->setSelectivityRatio(1);
        long nextInLine = getNextProcessorCoreIndex();
        cModule *cpuCore = getParentModule()->getSubmodule("cpuCore", nextInLine);
        sendDirect(msgToSend, cpuCore, "incomingBus");
    }
//    StreamingMessage *pk = check_and_cast<StreamingMessage *>(msg);
//    const char* sender = pk->getSender();
//    if (strstr(mySenders, sender) == NULL) {
//        delete msg;
//    } else {
//        publishCpuStateChanged(States::CPU_BUSY);
//        emit(rcvdPkSignal, pk);
//        sendAck(msg);
//        delete msg;
//
//        publishCpuStateChanged(States::CPU_IDLE);
//    }
    }

    void StreamingSink::finish() {
        cancelAndDelete(windowTimerMsg);
        if (!e2eLatencies.empty()) {
            std::sort(e2eLatencies.begin(), e2eLatencies.end());
            int idx = (int)std::ceil(0.99 * e2eLatencies.size()) - 1;
            double finalP99 = e2eLatencies[idx];
            emit(e2eP99Signal, finalP99);
            EV << getFullPath() << ": final e2e P99 = " << finalP99 << "s"
               << "  SLA = " << slaLatency << "s"
               << "  SLA " << (finalP99 > slaLatency ? "BREACHED" : "MET") << endl;
        }

        double totalGB = totalBytesReceived / 1e9;
        double totalCostUSD = totalGB * costPerGB;
        emit(linkCostSignal, totalCostUSD);
        EV << getFullPath() << ": total bytes received = " << totalBytesReceived
           << " B (" << totalGB << " GB)"
           << ", link cost = $" << totalCostUSD << " USD"
           << " (@ $" << costPerGB << "/GB)" << endl;
    }
} /* namespace ecsnetpp */
