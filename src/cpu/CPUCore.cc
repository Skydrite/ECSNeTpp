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

#include "CPUCore.h"
#include "../stask/ISTask.h"
#include "../power/States.h"

namespace ecsnetpp {

Define_Module(CPUCore);

void CPUCore::finish() {
//    cancelAndDelete(timerMsg);
    std::map<long, cQueue>::iterator it;
    for (it = processingQueueMap.begin(); it != processingQueueMap.end();
            ++it) {
        cQueue _q = it->second;
        if (!_q.isEmpty()) {
            _q.clear();
        }
    }
}

void CPUCore::initialize() {
    ackersEnabled = getAncestorPar("ackersEnabled").boolValue();
    perCoreFreq = getAncestorPar("perCoreFreq").doubleValue();
    parallelisationFactor = par("parallelisationFactor").doubleValue();
    threadsPerCore = getAncestorPar("threadsPerCore").longValue();
    totalCores = getAncestorPar("cores").longValue();
    isOnEdgeDevice = getAncestorPar("isEdgeDevice").boolValue();
    std::cout<< "Cores: " << getParentModule()->getFullPath() << " : " << totalCores << endl;
//    timerMsg = new cMessage();
//    timerMsg->setKind(2);
}

omnetpp::SimTime CPUCore::calculateDelay(bool isProcessingDelayInCpuCycles, double processingDelay, long threads) {
    // `threads` is the number of in-flight events INCLUDING the one we are
    // about to schedule. With FCFS pop ordering on independent timers, this
    // makes the head-of-queue event's wall-clock service time match
    // (queue_position) × base — i.e., the system behaves like FCFS M/G/1
    // with parallelism = threadsPerCore.
    if (!isProcessingDelayInCpuCycles) {
        double base = processingDelay * parallelisationFactor / (totalCores * 1000000000);    // ns → s
        long  effective = (threads > 0) ? threads : 1;
        double scale = (threadsPerCore > 0) ? (double)effective / threadsPerCore : 1.0;
        if (scale < 1.0) scale = 1.0;  // single event on multi-thread CPU does not run faster than base
        return omnetpp::SimTime(base * scale);
    }
    delay = 0;
    double cyclesPerEvent = processingDelay;
    if (perCoreFreq != 0) {
        delay = cyclesPerEvent / perCoreFreq;
    }
    if (delay < 0) {
//        std::cout << "LT 0 CPE=" << cyclesPerEvent << " PCF=" << perCoreFreq
//                << " D=" << delay << endl;
        delay = 0;
    }
    double _delay = threads > 0 ? (delay * threads / threadsPerCore) : delay;
//    std::cout << "DELAY= " << _delay << " CPE=" << cyclesPerEvent << " PCF="
//            << perCoreFreq << " T=" << threads << endl;
    return omnetpp::SimTime(_delay);
}

void CPUCore::handleMessage(cMessage *msg) {
    if (!msg->isSelfMessage()) {
        emit(ISTask::cpuStateChangedSignal, States::CPU_BUSY);
        StreamingMessage *msgToProcess = check_and_cast<StreamingMessage *>(msg);
        msgToProcess->setOperatorIngressTime(simTime());

        // Stamp queue depth for this hop (only for operator/sink hops, not source-local processing)
        if (msgToProcess->getPendingHopStamp()) {
            int hop = msgToProcess->getNumHops();
            if (hop >= 0 && hop < 8) {
                int totalQueued = 0;
                for (auto& kv : processingQueueMap) totalQueued += kv.second.getLength();
                msgToProcess->setHopQueueDepth(hop, totalQueued);
            }
        }

        bool isProcessingDelayInCpuCycles = msgToProcess->getIsProcessingDelayInCyclesPerEvent();
        double processingDelay = msgToProcess->getProcessingDelayPerEvent();
//        double cyclesPerEvent = msgToProcess->getCyclesPerEvent();
        int senderModuleId = msgToProcess->getSenderModuleId();
        // Aggregate in-flight events across all senderModuleId queues so that
        // calculateDelay sees the true contention level. processingQueueMap.size()
        // (number of sender keys) under-counts because chain topologies funnel
        // all events through a single supervisor → one effective sender ID at
        // the CPU regardless of upstream source count.
        long inflightBefore = 0;
        for (auto& kv : processingQueueMap) inflightBefore += kv.second.getLength();
        const omnetpp::SimTime delay = calculateDelay(isProcessingDelayInCpuCycles, processingDelay, inflightBefore + 1);
//        msgToProcess->setProcessingDelay(msgToProcess->getProcessingDelay() + delay.dbl());
        processingQueueMap[senderModuleId].insert(msgToProcess);
        cMessage *timerMsg = new cMessage();
        timerMsg->setKind(senderModuleId);
        scheduleAt(simTime() + delay, timerMsg);
    } else {
        StreamingMessage *msgToProcess = check_and_cast<StreamingMessage *>(
                processingQueueMap[msg->getKind()].pop());

        const omnetpp::SimTime _processingTime = simTime() - msgToProcess->getOperatorIngressTime();
        double _procdelay = msgToProcess->getProcessingDelay() + _processingTime.dbl();
//        std::cout << " CPU proc delay: " << msgToProcess->getSender() << _procdelay << endl;
        msgToProcess->setProcessingDelay(_procdelay);

        // Stamp per-hop processing delay, node label, and advance hop counter
        if (msgToProcess->getPendingHopStamp()) {
            int hop = msgToProcess->getNumHops();
            if (hop >= 0 && hop < 8) {
                msgToProcess->setHopProcMs(hop, _processingTime.dbl() * 1000.0);
                std::string label = std::string(msgToProcess->getSender()) + "@" + getParentModule()->getFullName();
                msgToProcess->setHopNodeLabel(hop, label.c_str());
                msgToProcess->setNumHops(hop + 1);
                msgToProcess->setPendingHopStamp(false);
            }
        }

        if (isOnEdgeDevice) {
            msgToProcess->setEdgeProcessingDelay(msgToProcess->getEdgeProcessingDelay() + _processingTime.dbl());
        }
//        std::cout << "Queue length: " << msg->getKind() << " : " << processingQueueMap[msg->getKind()].length() << endl;
        if (processingQueueMap[msg->getKind()].isEmpty()) {
            processingQueueMap.erase(msg->getKind());
        }
        cModule *senderModule = msgToProcess->getSenderModule();
        double selectivityRatio = msgToProcess->getSelectivityRatio();
        if (selectivityRatio > 1) {
            int _sratio = std::lround(selectivityRatio); // get the rounded value of the selectivity
            for (int j = 0; j < _sratio; j++) { // send a msg for each incoming msg
                sendDirect(msgToProcess->dup(), senderModule, "fromCPU");
            }
        } else {
            sendDirect(msgToProcess, senderModule, "fromCPU");
        }
        emit(ISTask::cpuStateChangedSignal, States::CPU_IDLE);
    }
}

} /* namespace ecsnetpp */
