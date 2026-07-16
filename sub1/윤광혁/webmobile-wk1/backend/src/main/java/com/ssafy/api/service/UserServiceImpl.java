/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  org.springframework.beans.factory.annotation.Autowired
 *  org.springframework.security.crypto.password.PasswordEncoder
 *  org.springframework.stereotype.Service
 *  org.springframework.transaction.annotation.Transactional
 */
package com.ssafy.api.service;

import com.ssafy.api.request.UserRegisterPostReq;
import com.ssafy.api.request.UserUpdatePatchReq;
import com.ssafy.api.service.UserService;
import com.ssafy.db.entity.Conference;
import com.ssafy.db.entity.User;
import com.ssafy.db.repository.ConferenceHistoryRepository;
import com.ssafy.db.repository.ConferenceRepository;
import com.ssafy.db.repository.UserConferenceRepository;
import com.ssafy.db.repository.UserRepository;
import com.ssafy.db.repository.UserRepositorySupport;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service(value="userService")
public class UserServiceImpl
implements UserService {
    @Autowired
    UserRepository userRepository;
    @Autowired
    UserRepositorySupport userRepositorySupport;
    @Autowired
    ConferenceRepository conferenceRepository;
    @Autowired
    UserConferenceRepository userConferenceRepository;
    @Autowired
    ConferenceHistoryRepository conferenceHistoryRepository;
    @Autowired
    PasswordEncoder passwordEncoder;

    @Override
    @Transactional
    public User createUser(UserRegisterPostReq userRegisterInfo) {
        User user = new User();
        user.setDepartment(userRegisterInfo.getDepartment());
        user.setPosition(userRegisterInfo.getPosition());
        user.setName(userRegisterInfo.getName());
        user.setUserId(userRegisterInfo.getUserId());
        user.setPassword(this.passwordEncoder.encode((CharSequence)userRegisterInfo.getPassword()));
        return (User)this.userRepository.save(user);
    }

    @Override
    @Transactional(readOnly=true)
    public User getUserByUserId(String userId) {
        return this.userRepositorySupport.findUserByUserId(userId).orElse(null);
    }

    @Override
    @Transactional(readOnly=true)
    public boolean existsByUserId(String userId) {
        return this.userRepositorySupport.findUserByUserId(userId).isPresent();
    }

    @Override
    @Transactional
    public User updateUser(String userId, UserUpdatePatchReq userUpdateInfo) {
        User user = this.getUserByUserId(userId);
        if (user == null) {
            return null;
        }
        user.setDepartment(userUpdateInfo.getDepartment());
        user.setPosition(userUpdateInfo.getPosition());
        user.setName(userUpdateInfo.getName());
        return (User)this.userRepository.save(user);
    }

    @Override
    @Transactional
    public void deleteUser(String userId) {
        User user = this.getUserByUserId(userId);
        if (user != null) {
            for (Conference conference : this.conferenceRepository.findAll()) {
                if (!conference.getOwnerId().equals(user.getId())) continue;
                this.userConferenceRepository.deleteByConferenceId(conference.getId());
                this.conferenceHistoryRepository.deleteByConferenceId(conference.getId());
            }
            this.conferenceRepository.deleteByOwnerId(user.getId());
            this.userConferenceRepository.deleteByUserId(user.getId());
            this.conferenceHistoryRepository.deleteByUserId(user.getId());
            this.userRepository.delete(user);
        }
    }

    @Override
    @Transactional(readOnly=true)
    public User getUserById(Long userId) {
        return this.userRepository.findById(userId).orElse(null);
    }
}

